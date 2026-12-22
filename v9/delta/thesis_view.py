"""Customer page for an executable thesis (R03): question → conditional answer → cash/share consequence → what breaks it →
next evidence on the first screen; definitions, assumptions, tested domain, cash-pool trace and identifiers on demand.
EN/FR, no script, every value escaped. Edits are GET-only previews; saving a new version needs the session CSRF token."""
from __future__ import annotations

import contextvars
import copy
import json
from decimal import Decimal as D, localcontext

from v9.delta import desk as K, thesis as T, workspace as w
from v9.delta.contracts import DeltaRefusal

X = {"en": {
    "none": "No thesis has been built for this company yet.", "holds": "Holds in the case tested", "fails": "Does not hold in the case tested", "unres": "Unresolved",
    "a_holds": "Cash available for operations stays {op} {thr} at every period end {f}–{t}. Tightest period: {b}, with {m} to spare.",
    "a_fails": "In {b}, cash available for operations is {m} short of the condition — an unmet funding requirement with no new financing assumed, not money held.",
    "a_unres": "Not computed: {miss}.", "a_cps_holds": "Cash available for operations per share at the end of {t} is {v} {ccy}, {op} {thr}.",
    "a_cps_fails": "Cash available for operations per share at the end of {t} is {v} {ccy}, short of {thr} by {m}.",
    "conseq": "Cash and share consequence", "c_line": "End of {t}: cash available for operations {cash}; {sh} million shares (scenario basis) → {cps} {ccy} per share. Reserved funds not available for these payments: {res}.",
    "breaks": "What breaks it", "restores": "What would restore it", "minimal": "Smallest sets of the supplied changes that break it",
    "m_note": "Inclusion-minimal among the supplied alternatives only — not the nearest, most likely or only failure.",
    "grid": "{failing} of {tested} tested combinations fail; {passing} hold. Counts, not probabilities; nothing is claimed between grid points.",
    "witness": "Exact counterexample (replays to the same result)", "next": "Next evidence that could change the answer", "review_rec": "review record", "compare_readings": "Compare the recorded readings side by side (draft; decides nothing)", "switch": "switches the answer",
    "noswitch": "does not switch the answer", "swing": "change in the tightest margin", "seek": "source to seek", "resolves": "resolves when", "resolved": "Resolved", "range_unknown": "candidate values unknown — not guessed",
    "src_unav": "source not accessible", "changed": "What changed with the latest filing", "old": "before", "new": "now", "delta": "change", "cutoff": "information cutoff",
    "controls": "Controlling evidence", "remaining": "Still uncertain", "edit": "Edit the condition", "threshold": "Condition: at or above ({unit})", "through": "Through year-end",
    "operator": "Comparison", "run": "Run", "save": "Save as new version", "unsaved": "Unsaved edit — this result uses your edited condition; the saved version is unchanged.",
    "details": "Definition, assumptions and method", "def": "Condition definition", "entity": "Entity", "unit": "Currency and unit", "period": "Period", "share_basis": "Share basis",
    "formula": "Formula", "policy": "Financing policy", "policy_v": "no new borrowing, equity proceeds, rollover or unrestricted release beyond the stated inputs",
    "case": "Case", "spec": "Specification", "assumptions": "Assumptions and their origin", "path": "Input", "value": "Value", "origin": "Origin", "note": "Note / source",
    "domain": "Tested domain", "status": "Result", "margin": "Margin", "year": "Year", "pools": "Which cash can pay which obligation", "pool": "Cash pool", "use": "Permitted use",
    "applied": "Applied", "binding_term": "Binding limit", "rules": "Rules applied", "binding": "Binding period and payments", "payment": "Payment", "amount": "Amount", "clause": "Source passage",
    "reverse": "Reverse conditions", "limits": "Limits", "ids": "Identifiers", "downloads": "Downloads", "dl_xlsx": "Thesis workbook (values)", "dl_bundle": "Offline replay bundle (zip)",
    "dl_base": "Formula workbook — base case", "dl_cx": "Formula workbook — counterexample", "other": "Other theses for this company", "draft": "Draft — not owner-approved. Demonstration inputs are labelled.",
    "SOURCE": "source", "DERIVED": "derived", "ASSUMPTION": "assumption", "CUSTOMER_INPUT": "your input", "HOLDS": "holds", "FAILS": "fails", "UNRESOLVED": "unresolved", "EXCLUDED": "excluded by rule", "REFUSED": "refused",
    "solved": "{label}: {req}, verified by substitution.", "infeasible": "{label}: not reachable within the permitted range (up to {ub}); still {sh} short at the maximum.",
    "unsupported": "{label}: no reverse solution offered ({st}).", "tested_ranges": "Tested ranges", "fixed": "all other inputs as in the base",
    "held": "Where this company is held (dated ETF weights)", "cond_demo": "Conditional result under the selected demonstration inputs — not a forecast about the company.",
    "cp_title": "Payment-date check", "witness_base": "The base case itself fails; every other tested combination is listed under the tested domain.", "cp_profile": "Allocation assumption", "cp_cash": "Cash at the payment date", "und_before": "undated principal before", "und_after": "undated principal after",
    "cp_note": "Starts from the previous period end ({prev}); dated payments: {dated}. The split of annual flows within the period is an assumption.", "cp_sens": "The result depends on the timing assumption.",
    "cp_allfail": "Short under every tested allocation.", "cp_allhold": "Covered under every tested allocation.", "bridge": "Which capital figure? Definition bridge", "br_measure": "Measure", "br_treat": "Modeled treatment",
    "br_unrec": "Not reconciled", "br_note": "Different measures are not contradictory evidence; each row states what it includes. Unreconciled items stay visible as separate scenarios.", "h_complete": "complete sponsor file", "h_partial": "partial snapshot", "h_note": "A cash shortfall here does not imply an equal fall in the share price or in these ETFs; no market-impact model is built.",
    "neg_ps": "A negative figure is a financing requirement per share, not cash held.", "same_cond": "Both columns use the condition shown above; the change is the effect of the newer evidence only.", "yends": "period ends", "orig": "original excerpt (English)", "thr_origin": "Threshold origin", "ev_scheduled": "scheduled", "ev_put": "put", "ev_matured": "maturity", "ev_converted_cash": "cash conversion", "br_inc": "includes", "br_exc": "excludes",
    "corr": "What the correction changed (same information cutoff)", "corr_same": "Both columns use the condition shown above and the same information cutoff; the change is the effect of the corrected evidence and method, not of new information.",
    "instr": "Debt instruments: contract matched to the reported balance", "series": "Series", "rate": "Rate", "maturity": "Maturity", "coupon": "Coupon", "contract": "Contract",
    "tl": "Contractual note payments through {y}", "date": "Date", "kind": "Kind", "principal": "principal", "coupon_k": "coupon", "not_mod": "Not modelled after the window", "src_times": "Source times",
    "avail": "public", "retr": "retrieved", "calc": "calculated", "recon": "Reconciliation",
    "ann": "Analyst draft (not an owner decision, not an engine input)", "ann_status": "observed status stays unknown; the release stays blocked either way", "rp": "Why it changed between the two filings (attribution)", "rp_step": "Change", "rp_note": "Sequential substitution in the order shown; the contributions add up exactly to the total. Scenario edits: none. The correction at the Q3 cutoff (method) is shown separately.",
    "rp_total": "Total", "rp_meth": "Correction at the Q3 cutoff (not new information), tightest margin", "rp_b": "Inside the first step: actual Jul–Sep lines against the Q2-based estimate", "rp_line": "Line", "rp_act": "Q3 actual", "rp_est": "Q2-based estimate", "rp_etf": "ETF weights shown above are the sponsors' 2 Nov 2026 files; no holdings dated at the Q2 report were retrieved, so none are shown or rescaled. A weight is not a predicted ETF return.",
    "rel": "Which restricted cash may pay what (release conditions)", "rel_none": "This scenario requests no restricted-cash release; every reserved account pays only its own permitted use. Release questions are ranked under Next evidence.",
    "rel_cond": "Condition", "rel_req": "Requested", "rel_allowed": "Allowed", "rel_applied": "Applied", "rel_ops": "Paid by operations instead", "rel_bind": "Binding prerequisite", "rel_fix": "Document that could resolve it",
    "rel_cat": "Release conditions from the contracts", "rel_pre": "Prerequisites", "rel_eff": "Effective", "rel_cap": "Cap", "rel_obs": "Observed",
    "rel_note": "A right to request funds is not a release made, and a scenario allocation is not an observed balance. A scenario may assume a prerequisite met; that assumption is shown and never approves a fact.",
    "rel_time": "Payment date before the release", "rel_time_note": "Cash at {date} ({pay}, {amt}) is {cash}: releases effective later ({later}) cannot pay it, and a later surplus does not cure it.",
    "MET": "met", "UNMET": "unmet", "UNKNOWN": "unknown", "ASSUMED_MET": "assumed met (scenario)", "ELIGIBLE": "eligible", "ELIGIBLE_UNDER_ASSUMPTION": "eligible only under the scenario's assumption",
    "BLOCKED_UNKNOWN": "blocked — prerequisite unknown", "BLOCKED_UNMET": "blocked — prerequisite unmet", "BLOCKED_NOT_YET_EFFECTIVE": "blocked — not yet effective in this period", "BLOCKED_NO_RELEASE": "blocked — no release clause",
    "BLOCKED_NO_CLAUSE": "blocked — no clause permits it", "SCENARIO_ALLOCATION": "scenario allocation (not an observed balance)", "from_": "from"},
    "fr": {
    "none": "Aucune thèse n'a encore été construite pour cette société.", "holds": "Tient dans le cas testé", "fails": "Ne tient pas dans le cas testé", "unres": "Non résolu",
    "a_holds": "La trésorerie disponible pour l'exploitation reste {op} {thr} à chaque fin de période {f}–{t}. Période la plus serrée : {b}, avec une marge de {m}.",
    "a_fails": "En {b}, la trésorerie disponible pour l'exploitation manque de {m} par rapport à la condition — un besoin de financement non couvert sans nouveau financement, pas un solde détenu.",
    "a_unres": "Non calculé : {miss}.", "a_cps_holds": "Trésorerie disponible pour l'exploitation par action fin {t} : {v} {ccy}, {op} {thr}.",
    "a_cps_fails": "Trésorerie disponible pour l'exploitation par action fin {t} : {v} {ccy}, inférieure de {m} à {thr}.",
    "conseq": "Conséquence sur la trésorerie et les actions", "c_line": "Fin {t} : trésorerie disponible pour l'exploitation {cash} ; {sh} millions d'actions (base du scénario) → {cps} {ccy} par action. Fonds réservés non disponibles pour ces paiements : {res}.",
    "breaks": "Ce qui la fait échouer", "restores": "Ce qui la rétablirait", "minimal": "Plus petits ensembles des changements fournis qui la font échouer",
    "m_note": "Minimaux par inclusion parmi les changements fournis seulement — ni l'échec le plus proche, ni le plus probable, ni le seul.",
    "grid": "{failing} des {tested} combinaisons testées échouent ; {passing} tiennent. Des comptes, pas des probabilités ; rien n'est affirmé entre les points testés.",
    "witness": "Contre-exemple exact (rejoué à l'identique)", "next": "Prochaine preuve qui pourrait changer la réponse", "review_rec": "dossier de revue", "compare_readings": "Comparer les lectures enregistrées côte à côte (brouillon ; ne décide rien)", "switch": "change la réponse", "noswitch": "ne change pas la réponse",
    "swing": "variation de la marge la plus serrée", "seek": "source à chercher", "resolves": "résolu quand", "resolved": "Résolu", "range_unknown": "valeurs candidates inconnues — non devinées",
    "src_unav": "source inaccessible", "changed": "Ce qui a changé avec le dernier dépôt", "old": "avant", "new": "maintenant", "delta": "variation", "cutoff": "date limite d'information",
    "controls": "Preuve déterminante", "remaining": "Encore incertain", "edit": "Modifier la condition", "threshold": "Condition : au moins ({unit})", "through": "Jusqu'à la fin de",
    "operator": "Comparaison", "run": "Calculer", "save": "Enregistrer comme nouvelle version", "unsaved": "Modification non enregistrée — ce résultat utilise votre condition ; la version enregistrée est inchangée.",
    "details": "Définition, hypothèses et méthode", "def": "Définition de la condition", "entity": "Entité", "unit": "Devise et unité", "period": "Période", "share_basis": "Base d'actions",
    "formula": "Formule", "policy": "Politique de financement", "policy_v": "aucun nouvel emprunt, produit d'actions, refinancement ou déblocage non restreint au-delà des données indiquées",
    "case": "Cas", "spec": "Spécification", "assumptions": "Hypothèses et leur origine", "path": "Donnée", "value": "Valeur", "origin": "Origine", "note": "Note / source",
    "domain": "Domaine testé", "status": "Résultat", "margin": "Marge", "year": "Année", "pools": "Quelle trésorerie peut payer quelle obligation", "pool": "Réserve de trésorerie", "use": "Usage permis",
    "applied": "Utilisé", "binding_term": "Limite contraignante", "rules": "Règles appliquées", "binding": "Période contraignante et paiements", "payment": "Paiement", "amount": "Montant", "clause": "Passage source",
    "reverse": "Conditions inverses", "limits": "Limites", "ids": "Identifiants", "downloads": "Téléchargements", "dl_xlsx": "Classeur de la thèse (valeurs)", "dl_bundle": "Paquet de rejeu hors ligne (zip)",
    "dl_base": "Classeur à formules — cas de base", "dl_cx": "Classeur à formules — contre-exemple", "other": "Autres thèses pour cette société", "draft": "Brouillon — non approuvé. Les données de démonstration sont signalées.",
    "SOURCE": "source", "DERIVED": "dérivé", "ASSUMPTION": "hypothèse", "CUSTOMER_INPUT": "votre donnée", "HOLDS": "tient", "FAILS": "échoue", "UNRESOLVED": "non résolu", "EXCLUDED": "exclu par règle", "REFUSED": "refusé",
    "solved": "{label} : {req}, vérifié par substitution.", "infeasible": "{label} : hors d'atteinte dans la plage permise (jusqu'à {ub}) ; manque encore {sh} au maximum.",
    "unsupported": "{label} : aucune solution inverse proposée ({st}).", "tested_ranges": "Plages testées", "fixed": "toutes les autres données comme dans le cas de base",
    "held": "Où cette société est détenue (poids datés dans les FNB)", "cond_demo": "Résultat conditionnel aux données de démonstration choisies — pas une prévision sur la société.",
    "cp_title": "Contrôle à la date de paiement", "witness_base": "Le cas de base échoue lui-même ; les autres combinaisons testées figurent dans le domaine testé.", "cp_profile": "Hypothèse de répartition", "cp_cash": "Trésorerie à la date de paiement", "und_before": "principal non daté avant", "und_after": "principal non daté après",
    "cp_note": "Part de la fin de période précédente ({prev}) ; paiements datés : {dated}. La répartition des flux annuels dans la période est une hypothèse.", "cp_sens": "Le résultat dépend de l'hypothèse de calendrier.",
    "cp_allfail": "Insuffisant sous toutes les répartitions testées.", "cp_allhold": "Couvert sous toutes les répartitions testées.", "bridge": "Quel chiffre d'investissement ? Rapprochement des définitions", "br_measure": "Mesure", "br_treat": "Traitement modélisé",
    "br_unrec": "Non rapproché", "br_note": "Des mesures différentes ne sont pas des preuves contradictoires ; chaque ligne indique ce qu'elle inclut. Les éléments non rapprochés restent visibles comme scénarios distincts.", "h_complete": "fichier complet du gestionnaire", "h_partial": "instantané partiel", "h_note": "Un manque de trésorerie ici n'implique pas une baisse égale du cours ni de ces FNB ; aucun modèle d'effet de marché n'est construit.",
    "neg_ps": "Un chiffre négatif est un besoin de financement par action, pas une trésorerie détenue.", "same_cond": "Les deux colonnes utilisent la condition affichée ci-dessus ; la variation reflète seulement la preuve plus récente.", "yends": "fins de période", "orig": "extrait original (anglais)", "thr_origin": "Origine du seuil", "ev_scheduled": "prévu", "ev_put": "put", "ev_matured": "échéance", "ev_converted_cash": "conversion en espèces", "br_inc": "inclut", "br_exc": "exclut",
    "corr": "Ce que la correction a changé (même date limite d'information)", "corr_same": "Les deux colonnes utilisent la condition affichée ci-dessus et la même date limite d'information ; la variation reflète la preuve et la méthode corrigées, pas une nouvelle information.",
    "instr": "Instruments de dette : contrat rapproché du solde publié", "series": "Série", "rate": "Taux", "maturity": "Échéance", "coupon": "Coupon", "contract": "Contrat",
    "tl": "Paiements contractuels des billets jusqu'en {y}", "date": "Date", "kind": "Nature", "principal": "principal", "coupon_k": "coupon", "not_mod": "Non modélisé après la fenêtre", "src_times": "Horodatage des sources",
    "avail": "public", "retr": "récupéré", "calc": "calculé", "recon": "Rapprochement",
    "ann": "Brouillon d'analyste (pas une décision du propriétaire, pas une donnée du moteur)", "ann_status": "le statut observé reste inconnu ; le déblocage reste bloqué dans les deux cas", "rp": "Pourquoi le résultat a changé entre les deux dépôts (attribution)", "rp_step": "Changement", "rp_note": "Substitution séquentielle dans l'ordre affiché ; les contributions s'additionnent exactement au total. Modifications de scénario : aucune. La correction à la date limite du T3 (méthode) est présentée à part.",
    "rp_total": "Total", "rp_meth": "Correction à la date limite du T3 (pas une nouvelle information), marge la plus serrée", "rp_b": "Dans la première étape : lignes réelles de juil.–sept. contre l'estimation fondée sur le T2", "rp_line": "Ligne", "rp_act": "Réel T3", "rp_est": "Estimation T2", "rp_etf": "Les poids des FNB ci-dessus viennent des fichiers des gestionnaires au 2 nov. 2026 ; aucun portefeuille daté du rapport du T2 n'a été récupéré, rien n'est donc affiché ni remis à l'échelle. Un poids n'est pas un rendement prévu du FNB.",
    "rel": "Quelle trésorerie réservée peut payer quoi (conditions de déblocage)", "rel_none": "Ce scénario ne demande aucun déblocage de trésorerie réservée ; chaque compte réservé ne paie que son usage permis. Les questions de déblocage sont classées sous Prochaine preuve.",
    "rel_cond": "Condition", "rel_req": "Demandé", "rel_allowed": "Permis", "rel_applied": "Utilisé", "rel_ops": "Payé par l'exploitation à la place", "rel_bind": "Condition préalable déterminante", "rel_fix": "Document qui pourrait la résoudre",
    "rel_cat": "Conditions de déblocage tirées des contrats", "rel_pre": "Conditions préalables", "rel_eff": "Date d'effet", "rel_cap": "Plafond", "rel_obs": "Observé",
    "rel_note": "Un droit de demander des fonds n'est pas un déblocage effectué, et une répartition de scénario n'est pas un solde observé. Un scénario peut supposer une condition remplie ; cette hypothèse est affichée et n'approuve jamais un fait.",
    "rel_time": "Date de paiement antérieure au déblocage", "rel_time_note": "Trésorerie au {date} ({pay}, {amt}) : {cash} ; les déblocages effectifs plus tard ({later}) ne peuvent pas la payer, et un excédent ultérieur ne la corrige pas.",
    "MET": "remplie", "UNMET": "non remplie", "UNKNOWN": "inconnue", "ASSUMED_MET": "supposée remplie (scénario)", "ELIGIBLE": "admissible", "ELIGIBLE_UNDER_ASSUMPTION": "admissible seulement selon l'hypothèse du scénario",
    "BLOCKED_UNKNOWN": "bloqué — condition inconnue", "BLOCKED_UNMET": "bloqué — condition non remplie", "BLOCKED_NOT_YET_EFFECTIVE": "bloqué — pas encore effectif dans la période", "BLOCKED_NO_RELEASE": "bloqué — aucune clause de déblocage",
    "BLOCKED_NO_CLAUSE": "bloqué — aucune clause ne le permet", "SCENARIO_ALLOCATION": "répartition de scénario (pas un solde observé)", "from_": "dès"}}
OPS = {"en": {">=": "at or above", ">": "above"}, "fr": {">=": "au moins à", ">": "au-dessus de"}}
QFR = {"Which construction spending may Black Pearl / Stingray notes proceeds pay, and when may they be released?": "Quelles dépenses de construction les produits des obligations Black Pearl / Stingray peuvent-ils payer, et quand peuvent-ils être débloqués ?",
       "Was the initial purchasers' $150m option on the 2032 notes exercised?": "L'option de 150 M$ des acheteurs initiaux sur les obligations 2032 a-t-elle été exercée ?",
       "When do the secured notes start amortizing (commencement dates)?": "Quand l'amortissement des obligations garanties commence-t-il (dates de mise en service) ?",
       "Interest on undrawn / floating facilities (revolver) if drawn": "Intérêts sur les facilités non tirées / variables (crédit renouvelable) en cas de tirage"}


LFR = {"FY2025 reported (16084)": "exercice 2025 publié (16084)", "H1 2026 annualized (21056)": "S1 2026 annualisé (21056)", "Q3 2026 report filed (new information); same condition and scenario policy": "Rapport du T3 2026 déposé (nouvelle information) ; même condition et même politique de scénario", 'Operating cash −40 each year': "Trésorerie d'exploitation −40 chaque année", '2029 capex overrun +100': "Dépassement d'investissement 2029 +100", 'All 2032 notes put on 1 Nov 2030': 'Put sur toutes les obligations 2032 le 1er nov. 2030', 'Operating cash change, each year 2028–2030': "Variation de la trésorerie d'exploitation, chaque année 2028–2030", 'Capex overrun in 2029 (not project-eligible)': "Dépassement d'investissement en 2029 (non admissible aux fonds de projet)", 'Holders put 2032 notes on 1 Nov 2030 (fraction)': 'Put des porteurs sur les obligations 2032 le 1er nov. 2030 (fraction)', 'no eligible release established': 'aucun déblocage admissible établi', 'demonstration capex paid from Black Pearl proceeds (1,500 allocated from unallocated proceeds in 2028)': 'investissements de démonstration payés par les produits Black Pearl (1 500 affectés depuis les produits non répartis en 2028)', 'not exercised (850.0)': 'non exercée (850,0)', 'exercised (1,000.0)': 'exercée (1 000,0)', "management's dated schedule (10-Q)": 'échéancier daté de la direction (10-Q)', 'Cipher Compute commencing 1 Jan 2027': 'mise en service de Cipher Compute le 1er janv. 2027', 'both commencing 1 Jul 2027': 'les deux mises en service le 1er juil. 2027', 'Black Pearl indenture §4.23 and Stingray indenture §4.17 (proceeds accounts) plus the 10-Q split of restricted cash by project': 'Acte Black Pearl §4.23 et acte Stingray §4.17 (comptes de produits) et la répartition par projet de la trésorerie réservée dans le 10-Q', 'Q3 2026 10-Q subsequent-events note or an 8-K': 'Note sur les événements postérieurs du 10-Q T3 2026 ou un 8-K', 'Barber Lake datacenter lease (Phase I definition; not filed) and Black Pearl Final Commencement notice': 'Bail du centre de données Barber Lake (définition de la phase I ; non déposé) et avis de mise en service définitive de Black Pearl', 'credit agreement pricing grid; draw notices': 'grille de tarification de la convention de crédit ; avis de tirage', 'eligible project costs and release conditions are located with dates; the 10-Q allocation by project is found': 'les coûts admissibles et les conditions de déblocage sont trouvés avec leurs dates ; la répartition par projet est trouvée', 'a filing states exercise or expiry': "un dépôt indique l'exercice ou l'expiration", 'commencement is observed in a filing': 'la mise en service est constatée dans un dépôt', 'a draw and its rate are reported': 'un tirage et son taux sont publiés', 'Operating cash needed in 2030': "Trésorerie d'exploitation nécessaire en 2030", 'Black Pearl release needed in 2030 (400 of 2030 capex eligible; 1,500 of proceeds allocated in 2028)': "Déblocage Black Pearl nécessaire en 2030 (400 d'investissements 2030 admissibles ; 1 500 de produits affectés en 2028)"}


DW = {"en": {"h": "Payment on its due date (dated receipts)", "due": "Due on {d}", "paid": "paid on that date", "unpaid": "unpaid then", "first": "first unpaid", "covered": "paid in full when due",
             "PAID_WHEN_DUE": "paid in full when due", "SHORT_WHEN_DUE": "not paid in full when due", "UNRESOLVED_TIMING": "unresolved: a receipt's date is unknown, so it may or may not have arrived before the payment (never treated as on time)",
             "UNRESOLVED_SAME_DAY_ORDER": "unresolved: a receipt falls on the payment day and the same-day order is not stated (receipts-first and payments-first give different answers)", "NOT_RUN": "not computed",
             "end": "Cash at the end of the period, dated engine (an unpaid amount is not paid later)", "pe": "Period-end arithmetic of all requested flows (not on-time coverage)",
             "later": "A later receipt changes later cash only; it does not make the payment on time.", "rid": "Receipt", "amt": "Amount", "date": "Date", "occ": "Occurrence", "orig": "Amount from", "st": "In this check",
             "unknown_date": "date unknown", "RECEIVED": "received (completed)", "ASSUMED": "assumed to occur", "PLANNED": "planned (not cash unless confirmed)", "CAPACITY": "capacity or facility (not a receipt)",
             "CUSTOMER_INPUT": "customer input", "ASSUMPTION": "assumption", "SOURCE": "source", "DERIVED": "derived (computed from two located source cells)", "dv_h": "Derived amount {r}: how it is computed and what is assumed", "dv_eq": "Computation (exact, deterministic)", "dv_res": "Derived flow", "dv_per": "period", "dv_ops": "Operands (pinned source cells)", "dv_role_LONGER": "longer cumulative period", "dv_role_SHORTER": "shorter cumulative period", "dv_doc": "document", "dv_loc": "cell", "dv_pub": "published", "dv_open": "open the source", "dv_asm": "Assumption (yours, not a source fact): this past flow is used as a future receipt on {d}", "dv_sup": "Support: no stronger than its weakest operand — both cells are located in their documents; what the numbers mean has not been reviewed. A correct subtraction is not proof that this cash will be received.", "BEFORE_DUE_DATE": "counted before the due date", "AFTER_DUE_DATE": "after the due date (later cash only)",
             "SAME_DAY_AS_PAYMENT": "same day as the payment (order not stated)", "NOT_COUNTED_UNKNOWN_DATE": "not counted: date unknown", "NOT_COUNTED_PLANNED": "not counted: planned, not confirmed", "NOT_A_RECEIPT_CAPACITY": "not counted: capacity is not a receipt",
             "same_day": "Same-day order not stated: receipts-first and payments-first are both tested; no intraday convention is assumed.", "basis": "Starting cash is the previous period-end cash plus the stated allocation of the period's other flows up to the payment date (an assumption); the receipts and the payment are dated.",
             "scen": "Tested order", "sup": "source support", "SUPPORTED": "supported", "NOT_SUPPORTED": "not currently supported — this receipt cannot keep a supported label", "STALE": "stale — a newer revision of the source context exists", "MISSING": "missing source context",
             "relies": "This answer relies on a receipt whose cited source is not currently supported.", "UNRESOLVED_INCOMPLETE_ORDERS": "unresolved: not every order consistent with the stated edges was tested (a cap is not certainty)",
             "ord": "same-day order", "o_h": "Same-day order", "o_stated": "stated", "o_unstated": "not stated — every named order compatible with the stated edges is tested", "o_edge": "then", "o_by": "Result by tested order", "o_excl": "excluded by a stated edge",
             "o_res": "Resolves when", "o_range": "unpaid then, depending on the order", "o_tested": "orders tested", "o_untested": "edge-consistent orders not tested", "UNKNOWN": "not stated", "RECEIPTS_FIRST": "receipts before the payment", "PAYMENTS_FIRST": "the payment before receipts", "plan": "Open these inputs as a dated plan (prefilled editor; nothing is saved until you save it there)", "proj": "Project", "open": "Open the editor"},
      "fr": {"h": "Paiement à son échéance (encaissements datés)", "due": "Dû le {d}", "paid": "payé à cette date", "unpaid": "impayé à cette date", "first": "premier impayé", "covered": "intégralement payé à l'échéance",
             "PAID_WHEN_DUE": "intégralement payé à l'échéance", "SHORT_WHEN_DUE": "non intégralement payé à l'échéance", "UNRESOLVED_TIMING": "non résolu : la date d'un encaissement est inconnue ; il a pu arriver avant ou après le paiement (jamais traité comme ponctuel)",
             "UNRESOLVED_SAME_DAY_ORDER": "non résolu : un encaissement tombe le jour du paiement et l'ordre du jour n'est pas indiqué (encaissements d'abord et paiements d'abord donnent des réponses différentes)", "NOT_RUN": "non calculé",
             "end": "Trésorerie en fin de période, moteur daté (un impayé n'est pas payé plus tard)", "pe": "Arithmétique de fin de période de tous les flux demandés (pas la couverture à l'échéance)",
             "later": "Un encaissement postérieur ne change que la trésorerie ultérieure ; il ne rend pas le paiement ponctuel.", "rid": "Encaissement", "amt": "Montant", "date": "Date", "occ": "Réalisation", "orig": "Montant tiré de", "st": "Dans ce contrôle",
             "unknown_date": "date inconnue", "RECEIVED": "reçu (réalisé)", "ASSUMED": "supposé se réaliser", "PLANNED": "prévu (pas de trésorerie sans confirmation)", "CAPACITY": "capacité ou facilité (pas un encaissement)",
             "CUSTOMER_INPUT": "saisie du client", "ASSUMPTION": "hypothèse", "SOURCE": "source", "DERIVED": "dérivé (calculé à partir de deux cellules sources localisées)", "dv_h": "Montant dérivé {r} : comment il est calculé et ce qui est supposé", "dv_eq": "Calcul (exact, déterministe)", "dv_res": "Flux dérivé", "dv_per": "période", "dv_ops": "Opérandes (cellules sources épinglées)", "dv_role_LONGER": "période cumulée la plus longue", "dv_role_SHORTER": "période cumulée la plus courte", "dv_doc": "document", "dv_loc": "cellule", "dv_pub": "publié", "dv_open": "ouvrir la source", "dv_asm": "Hypothèse (la vôtre, pas un fait source) : ce flux passé est utilisé comme encaissement futur le {d}", "dv_sup": "Appui : jamais plus fort que son opérande le plus faible — les deux cellules sont localisées dans leurs documents ; le sens des chiffres n'a pas été revu. Une soustraction exacte ne prouve pas que cette trésorerie sera reçue.", "BEFORE_DUE_DATE": "compté avant l'échéance", "AFTER_DUE_DATE": "après l'échéance (trésorerie ultérieure seulement)",
             "SAME_DAY_AS_PAYMENT": "le jour du paiement (ordre non indiqué)", "NOT_COUNTED_UNKNOWN_DATE": "non compté : date inconnue", "NOT_COUNTED_PLANNED": "non compté : prévu, non confirmé", "NOT_A_RECEIPT_CAPACITY": "non compté : une capacité n'est pas un encaissement",
             "same_day": "Ordre du jour non indiqué : encaissements d'abord et paiements d'abord sont tous deux testés ; aucune convention intrajournalière n'est supposée.", "basis": "La trésorerie de départ est celle de la fin de période précédente plus la répartition déclarée des autres flux de la période jusqu'à la date de paiement (une hypothèse) ; les encaissements et le paiement sont datés.",
             "scen": "Ordre testé", "sup": "appui de la source", "SUPPORTED": "étayé", "NOT_SUPPORTED": "non étayé actuellement — cet encaissement ne peut pas garder une étiquette étayée", "STALE": "périmé — une révision plus récente du contexte source existe", "MISSING": "contexte source introuvable",
             "relies": "Cette réponse repose sur un encaissement dont la source citée n'est pas étayée actuellement.", "UNRESOLVED_INCOMPLETE_ORDERS": "non résolu : tous les ordres compatibles avec les ordres indiqués n'ont pas été testés (un plafond n'est pas une certitude)",
             "ord": "ordre du jour", "o_h": "Ordre du jour", "o_stated": "indiqué", "o_unstated": "non indiqué — chaque ordre nommé compatible avec les ordres indiqués est testé", "o_edge": "puis", "o_by": "Résultat par ordre testé", "o_excl": "exclu par un ordre indiqué",
             "o_res": "Se résout quand", "o_range": "impayé à cette date, selon l'ordre", "o_tested": "ordres testés", "o_untested": "ordres compatibles non testés", "UNKNOWN": "non indiqué", "RECEIPTS_FIRST": "encaissements avant le paiement", "PAYMENTS_FIRST": "le paiement avant les encaissements", "plan": "Ouvrir ces données comme plan daté (éditeur prérempli ; rien n'est enregistré avant que vous l'enregistriez)", "proj": "Projet", "open": "Ouvrir l'éditeur"}}


def dw(k, lang):
    return DW["fr" if lang == "fr" else "en"].get(k, k)


def receipt_support(desk, cp) -> dict:
    """R03-28 W03 c: the current support of each source-stated receipt amount (a missing or stale context cannot keep its label)."""
    out = {}
    if desk is None:
        return out
    from v9.delta import citectx as CX, research as R
    st = R.ResearchStore(desk.root)
    for r_ in cp.get("receipts") or []:
        if r_.get("origin") != "SOURCE" or not r_.get("ref"):
            continue
        i_, _, rv = r_["ref"].partition("@")
        try:
            rec = st.get(i_, int(rv))
            if st.history(i_)[-1]["revision"] != rec["revision"]:
                out[r_["id"]] = "STALE"; continue
            out[r_["id"]] = "SUPPORTED" if CX.check(desk, rec)["state"] == "SUPPORTED" else "NOT_SUPPORTED"
        except (DeltaRefusal, ValueError, KeyError, TypeError):
            out[r_["id"]] = "MISSING"
    return out


def order_html(d, lang, sup) -> str:
    """R03-29 W01 a: the same-day order the check used, each statement with its basis (cited context and its current support, or
    an explicit assumption), the orders tested or excluded, and what would resolve an order-dependent answer."""
    e = K.esc; od = d.get("order") or {}; cl = " :" if lang == "fr" else ":"
    pv = lambda x: (f'{dw("SOURCE", lang)} {x.get("ref") or ""} — {dw("sup", lang)}{cl} {dw(sup.get(x.get("ref"), "MISSING"), lang)}' if x.get("basis") == "SOURCE" else f'{dw("ASSUMPTION", lang)}{(": " if lang != "fr" else " : ") + x["note"] if x.get("note") else ""}')
    st_ = od.get("stated") or "UNKNOWN"
    o = [f'<div data-order-stated="{e(st_)}"><h4>{e(dw("o_h", lang))}</h4><p>' + (f'{e(dw("o_stated", lang))}{cl} <b>{e(dw(st_, lang))}</b> ({e(pv(od))})' if st_ != "UNKNOWN" else e(dw("o_unstated", lang))) + "</p>"]
    if od.get("edges"):
        o.append("<ul>" + "".join(f'<li data-order-edge="{e(x["earlier"])}:{e(x["later"])}:{e(x.get("basis") or "")}">{e(x["earlier"])} {e(dw("o_edge", lang))} {e(x["later"])} ({e(pv(x))})</li>' for x in od["edges"]) + "</ul>")
    o.append(f'<p class="mut" data-order-tested="{len(od.get("orders_tested") or [])}:{od.get("tested_orders_count") or 0}:{od.get("untested_edge_consistent") or 0}">{e(dw("o_tested", lang))}{cl} {e(", ".join(dw(x, lang) for x in od.get("orders_tested") or []))}'
             + "".join(f' · {e(dw(k, lang))} — {e(dw("o_excl", lang))}' for k in (od.get("orders_excluded") or {}))
             + (f' · {od["untested_edge_consistent"]} {e(dw("o_untested", lang))}' if od.get("untested_edge_consistent") else "") + "</p>")
    if od.get("resolves_when"):
        fr_res = ("une source indique si les encaissements du jour se règlent avant ou après le paiement\u00a0; la réponse dépend de cet ordre" if d["state"] == "UNRESOLVED_SAME_DAY_ORDER"
                  else "davantage d’ordres compatibles sont testés ou l’ordre est indiqué")
        o.append(f'<p data-order-resolves="1">{e(dw("o_res", lang))}{cl} {e(od["resolves_when"] if lang != "fr" else fr_res)}</p>')
    o.append("</div>")
    return "".join(o)


def receipt_support_refs(desk, refs) -> dict:
    """Current support of the cited contexts named by order statements (same rule as receipts: missing or stale cannot keep the label)."""
    out = {}
    if desk is None:
        return out
    from v9.delta import citectx as CX, research as R
    st = R.ResearchStore(desk.root)
    for ref in refs:
        i_, _, rv = (ref or "").partition("@")
        try:
            rec = st.get(i_, int(rv))
            out[ref] = "STALE" if st.history(i_)[-1]["revision"] != rec["revision"] else ("SUPPORTED" if CX.check(desk, rec)["state"] == "SUPPORTED" else "NOT_SUPPORTED")
        except (DeltaRefusal, ValueError, KeyError, TypeError):
            out[ref] = "MISSING"
    return out


DF = {"en": {"now": "Derived amount {r} ({ref}) on this desk now", "RECOMPUTED_SAME": "both pinned cells still read as saved", "UNRESOLVED_INPUT_CHANGED": "a pinned cell now reads differently — this saved version keeps its pinned operands",
              "UNRESOLVED_INPUT_MISSING": "a pinned document cannot be read now — this saved version keeps its pinned operands", "RESULT_DIFFERS": "the bridge result differs from its pinned operands", "BRIDGE_MISSING": "the bridge record is not on this desk",
              "succ": "A source revision produced {ref}: {eq}", "carry": "Preview this question with {ref} (a new version; this one stays as saved)"},
      "fr": {"now": "Montant dérivé {r} ({ref}) sur ce bureau maintenant", "RECOMPUTED_SAME": "les deux cellules épinglées se lisent comme enregistrées", "UNRESOLVED_INPUT_CHANGED": "une cellule épinglée se lit maintenant autrement — cette version garde ses opérandes épinglés",
              "UNRESOLVED_INPUT_MISSING": "un document épinglé ne peut pas être lu maintenant — cette version garde ses opérandes épinglés", "RESULT_DIFFERS": "le résultat du pont diffère de ses opérandes épinglés", "BRIDGE_MISSING": "le pont n'est pas sur ce bureau",
              "succ": "Une révision de source a produit {ref} : {eq}", "carry": "Prévisualiser cette question avec {ref} (nouvelle version ; celle-ci reste telle qu'enregistrée)"}}


def derived_follow_html(desk, lang, tkr, tid, ver, d) -> str:
    """R03-30 W03: for each derived amount of a saved question, its bridge's state now and a link (identifiers only) to preview a new
    question version with a revised successor bridge. Nothing is written by this page."""
    from v9.delta import authoring as A
    e = K.esc; t_ = DF["fr" if lang == "fr" else "en"]; o = []
    for i, r_ in enumerate(d.get("receipts") or [], 1):
        if r_.get("origin") != "DERIVED" or not r_.get("ref"):
            continue
        ds = A.derived_status(desk, r_["ref"])
        o.append(f'<p data-derived-now="{e(r_["id"])}:{e(ds["state"])}">{e(t_["now"].format(r=r_["id"], ref=r_["ref"]))}: {e(t_.get(ds["state"], ds["state"]))}</p>')
        for s_ in ds["successors"]:
            href = K.href("/question", lang, {"tid": tid, "v": ver, f"dvnew_{r_['id'][1:]}": s_["ref"], "company": tkr})
            o.append(f'<p data-derived-successor="{e(s_["ref"])}">{e(t_["succ"].format(ref=s_["ref"], eq=s_.get("equation") or ""))} · <a href="{e(href)}">{e(t_["carry"].format(ref=s_["ref"]))}</a></p>')
    return "".join(o)


def derived_html(r_, lang, unit) -> str:
    """R03-30 W02 a/d: one derived receipt — the exact computation, both pinned operands with their document, cell, period, publication and a
    link to the archived source, the derived period, the separate assumption of using it as a future receipt, and its support ceiling."""
    from v9.delta import source_view as SV
    e = K.esc; dv = r_["derived"]; cl = " :" if lang == "fr" else ":"; res = dv.get("result") or {}; per = res.get("period") or {}
    ops = []
    for o_ in dv.get("operands") or []:
        loc = o_.get("locator") or {}; p_ = o_.get("period") or {}
        opn = SV.open_html(lang, dw("dv_open", lang), o_.get("url") or "", o_.get("label") or None, sha=o_.get("doc_sha256")) if o_.get("doc_sha256") else None      # R03-50 wf (C)
        ops.append(f'<li data-derived-operand="{e(o_.get("role") or "")}" data-operand-oid="{e(o_.get("oid") or "")}">{e(dw("dv_role_" + str(o_.get("role")), lang))}{cl} <b>{e(_n(o_.get("value"), lang))}</b> ({e(o_.get("raw") or "")}) · '
                   f'{e(o_.get("label") or "")} · {e(dw("dv_per", lang))} {e(p_.get("start") or "?")} → {e(p_.get("end") or "?")} · {e(dw("dv_doc", lang))} {e((o_.get("doc_sha256") or "")[:12])} · '
                   f'{e(dw("dv_loc", lang))} {e(str(loc.get("table")))}/{e(str(loc.get("row")))}/{e(str(loc.get("col")))} · {e(dw("dv_pub", lang))} {e((o_.get("published_at") or o_.get("retrieved_at") or "?")[:10])}'
                   + (f' · {opn}' if opn else "") + "</li>")
    return (f'<section data-derived-input="{e(r_["id"])}" data-derived-ref="{e(r_.get("ref") or "")}" data-derived-value="{e(res.get("value") or "")}" data-derived-period="{e(per.get("start") or "")}:{e(per.get("end") or "")}">'
            f'<h4>{e(dw("dv_h", lang).format(r=r_["id"]))}</h4><p><span class="tag" data-label="DERIVED">{e("DÉRIVÉ" if lang == "fr" else "DERIVED")}</span> {e(dw("DERIVED", lang))} · {e(dw("dv_eq", lang))}{cl} <code>{e(dv.get("equation") or "")}</code> · '
            f'{e(dw("dv_res", lang))}{cl} {e(_n(res.get("value"), lang))} {e(unit)} · {e(dw("dv_per", lang))} {e(per.get("start") or "?")} → {e(per.get("end") or "?")} · {e(r_.get("ref") or "")}</p>'
            f'<p>{e(dw("dv_ops", lang))}</p><ul>{"".join(ops)}</ul>'
            f'<p><span class="tag" data-label="ASSUMPTION">{e("HYPOTHÈSE" if lang == "fr" else "ASSUMPTION")}</span> {e(dw("dv_asm", lang).format(d=r_.get("date") or dw("unknown_date", lang)))} ({e(dw(r_.get("occurrence"), lang))}): {e(r_.get("note") or "")}</p>'
            f'<p class="mut" data-derived-support="UNREVIEWED">{e(dw("dv_sup", lang))}</p></section>')


def dated_html(c_, lang, unit, *, desk=None, period_end=None, pid_hint="") -> str:
    """R03-28 W03 b/d: due, paid on the due date, unpaid then and the first unpaid date, from the dated plan engine; each receipt with its
    date, occurrence, origin and how it enters the check; on-time coverage kept apart from end-of-horizon arithmetic."""
    e = K.esc; d = c_["dated"]; cl = " :" if lang == "fr" else ":"; st_ = d["state"]; sup = receipt_support(desk, c_.get("_cp") or {"receipts": d.get("receipts")})
    od_ = d.get("order") or {}; sup_o = receipt_support_refs(desk, [x.get("ref") for x in [od_] + list(od_.get("edges") or []) if x.get("basis") == "SOURCE" and x.get("ref")])
    full = d.get("precision") == w.PRECISION_FULL; ex = full or d.get("precision") == w.PRECISION_EXACT     # R03-33: spec/3 dated results are exact-2
    _n = (lambda v, lang: _n_exact(v, lang)) if ex else _n_legacy                # R03-32: an exact result is shown to its last stated digit
    o = [f'<section data-dated-check="{e(st_)}" data-precision="{e(w.PRECISION_FULL if full else (w.PRECISION_EXACT if ex else w.PRECISION_LEGACY))}"><h3>{e(dw("h", lang))}</h3>',
         f'<p class="mut" data-precision-note="1">{e(PREC_NOTE["full" if full else ("exact" if ex else "legacy")][lang if lang == "fr" else "en"])}</p>']
    if d.get("scale"):                                                          # R03-33: a rational opening ran on a common integer scale
        o.append(f'<p class="mut" data-dated-scale="{e(d["scale"]["factor"])}">{e(PREC_NOTE["scale"][lang if lang == "fr" else "en"].format(k=d["scale"]["factor"]))}</p>')
    if not full and c_.get("exact_differs"):                                     # R03-32: the recorded legacy answer differs from the exact calculation (display only)
        xd = c_["exact_differs"]
        o.append(f'<p class="chg" data-exact-differs="{e(xd.get("state") or "")}:{e(str(xd.get("unpaid_at_due")))}"><strong>{e(PREC_NOTE["differs"][lang if lang == "fr" else "en"].format(s=dw(xd.get("state"), lang), u=_n_exact(xd.get("unpaid_at_due"), lang)))}</strong></p>')
    if st_ == "NOT_RUN":
        o.append(f'<p class="chg" data-dated-state="NOT_RUN">{e(dw("NOT_RUN", lang))}{cl} {e(d.get("reason") or "")} {e(d.get("detail") or "")}</p>')
    else:
        fu = d.get("first_unpaid")
        o.append(f'<p data-dated-state="{e(st_)}" data-dated-due="{e(d["due"])}" data-dated-paid="{e(d.get("paid_at_due") or "")}" data-dated-unpaid="{e(d.get("unpaid_at_due") or "")}"'
                 f' data-dated-first="{e((fu or {}).get("date") or "")}:{e((fu or {}).get("amount") or "")}"><strong>{e(dw("due", lang).format(d=d["due_date"]))}{cl} {e(_n(d["due"], lang))} {e(unit)}</strong> · '
                 f'{e(dw("paid", lang))}{cl} {e(_n(d.get("paid_at_due"), lang))} · {e(dw("unpaid", lang))}{cl} {e(_n(d.get("unpaid_at_due"), lang))} — <b>{e(dw(st_, lang))}</b>'
                 + (f' · {e(dw("first", lang))}{cl} {e(fu["date"])}, {e(_n(fu["amount"], lang))}' if fu else "") + "</p>")
        if len(d.get("scenarios") or []) > 1:
            o.append("<ul>" + "".join(f'<li data-dated-scenario="{e(s_["order"] or s_["name"])}">{e(dw("scen", lang))} {e(dw(s_["order"], lang) if s_.get("order") else s_["name"])}{cl} {e(dw("paid", lang))} {e(_n(s_["paid"], lang))}, {e(dw("unpaid", lang))} {e(_n(s_["unpaid"], lang))}</li>' for s_ in d.get("scenarios") or []) + "</ul>")
        if d.get("unpaid_depends_on_order"):
            o.append(f'<p data-unpaid-range="{e(d["unpaid_range"][0])}:{e(d["unpaid_range"][1])}">{e(dw("o_range", lang))}{cl} {e(_n(d["unpaid_range"][0], lang))} – {e(_n(d["unpaid_range"][1], lang))}</p>')
        o.append(order_html(d, lang, sup_o))
        o.append(f'<p data-dated-end="{e(d.get("end_cash") or "")}">{e(dw("end", lang))}{cl} {e(_n(d.get("end_cash"), lang))} {e(unit)}</p>')
        if period_end is not None:
            o.append(f'<p class="mut" data-period-end-arith="{e(period_end)}">{e(dw("pe", lang))}{cl} {e(_n(period_end, lang))} {e(unit)}</p>')
    rows = []
    for r_ in d.get("receipts") or []:
        orig = dw(r_.get("origin"), lang) + (f' {r_["ref"]} — {dw("sup", lang)}{cl} {dw(sup.get(r_["id"], "MISSING"), lang)}' if r_.get("origin") == "SOURCE" else (f' {r_["ref"]}' if r_.get("origin") == "DERIVED" else ""))
        rows.append([f'<span data-receipt="{e(r_["id"])}">{e(r_["id"])}</span> {e(r_.get("label") or "")}', e(_n(r_.get("amount"), lang)), e(r_.get("date") or dw("unknown_date", lang)), e(dw(r_.get("occurrence"), lang)), e(orig),
                     f'<span data-receipt-status="{e(r_["status"])}">{e(dw(r_["status"], lang))}</span>' + (f'<br><small>{e(r_["note"])}</small>' if r_.get("note") else "")])
    if rows:
        o.append(K.table(dw("h", lang), [dw("rid", lang), dw("amt", lang), dw("date", lang), dw("occ", lang), dw("orig", lang), dw("st", lang)], rows, numeric_from=9))
    for r_ in d.get("receipts") or []:                                          # R03-30 W02: a derived amount shows both operands, the computation and the assumption
        if r_.get("derived"):
            o.append(derived_html(r_, lang, unit))
    if any(v != "SUPPORTED" for v in list(sup.values()) + list(sup_o.values())):
        o.append(f'<p class="flash" role="alert" data-receipt-support="NOT_SUPPORTED">{e(dw("relies", lang))}</p>')
    o.append(f'<p class="mut">{e(dw("later", lang))} {e(dw("same_day", lang))} {e(dw("basis", lang))}</p>')
    if desk is not None and d.get("plan"):
        try:
            from v9.delta import funding_view as FV, rproject as RP
            projs = [{"id": r_["id"], "name": r_["name"]} for r_ in RP.current(desk)]
        except (DeltaRefusal, OSError, KeyError):                                 # the prefill link is a convenience; the check above does not depend on it
            projs = []
        if projs:
            f_ = FV.plan_to_form(d["plan"], lang)
            hid = "".join(f'<input type="hidden" name="{e(k)}" value="{K.esc_exact(str(v))}">' for k, v in sorted(f_.items()) if v not in (None, ""))
            opts = "".join(f'<option value="{K.esc_exact(p_["id"])}"{" selected" if p_["id"] == pid_hint else ""}>{e(p_["id"])} — {e(p_.get("name") or "")}</option>' for p_ in projs)
            o.append(f'{K.prg_open("/project/funding", lang, data="data-dated-plan-link")}<input type="hidden" name="fpm" value="edit">{hid}'   # R03-52 xj (XJ-PRG-01): the plan's values never in an address
                     f'<label>{e(dw("proj", lang))} <select name="pid">{opts}</select></label> <button>{e(dw("open", lang))}</button><br><small>{e(dw("plan", lang))}</small></form>')
    o.append("</section>")
    return "".join(o)


def _stress_label(v, lang) -> str:
    """R03-52 xj (R0352-XJ-FRTXT-01): a stress variable's label the same way the stress page shows it (its French wording table)."""
    from v9.delta import stress_view as _SVW
    return _SVW.tr(v, lang)


def tr(v, lang, page=True):
    """A spec-supplied label: bilingual {en, fr} dict, or an English string with a French display translation (CIFR specs).
    page=False (thesis_export workbooks): the translation bytes of earlier builds; a page shows LFR/QFR with French typography (R03-43 xl)."""
    if isinstance(v, dict):
        return K.L(v, lang, page)
    if lang == "fr" and isinstance(v, str):
        from v9.delta.i18n_fr import fr as _fr, fr_page as _frp
        if v in LFR or v in QFR:
            t_ = LFR.get(v, QFR.get(v))
            return _frtypo.fr(t_, keep=_frtypo.quoted_from(t_, v)) if page else t_      # R03-43 xf2: source quotations keep their bytes
        return (_frp if page else _fr)(v)
    return "" if v is None else v


MISS = {T.CONVERSION_SCALE: {"en": "one scale for money and shares (the case uses two, so this saved question cannot add shares issued on conversion; save a new version, which converts them)",
                             "fr": "une seule échelle pour la monnaie et les actions (le dossier en utilise deux ; cette question enregistrée ne peut pas ajouter les actions émises à la conversion ; enregistrez une nouvelle version, qui les convertit)"}}


def miss_text(items, lang) -> str:
    return ", ".join(MISS.get(m, {}).get("fr" if lang == "fr" else "en", m) for m in items)


def x(k, lang):
    return X["fr" if lang == "fr" else "en"][k]


_UNIT_FR = {"units": "unités", "thousands": "milliers", "millions": "millions", "billions": "milliards"}


def unit_fr(u, ccy):
    """R03-52 xj (R0352-XJ-FRUNIT-01): a money unit of the product's own shape '<CCY> units|thousands|millions|billions' in French
    ('unités de USD'); any other unit text is returned as stored."""
    if isinstance(u, str) and isinstance(ccy, str) and ccy and u.startswith(ccy + " ") and u[len(ccy) + 1:] in _UNIT_FR:
        return f"{_UNIT_FR[u[len(ccy) + 1:]]} de {ccy}"
    return u


def unit_label(spec, lang, page=True):
    """The case's money unit as shown. French files (page=False: research brief claims) keep their earlier bytes ('<CCY> millions' only)."""
    u = spec["unit"]
    if lang == "fr" and page:
        return unit_fr(u, spec.get("currency"))
    return f"millions de {spec['currency']}" if lang == "fr" and u == f"{spec['currency']} millions" else u


_XD = contextvars.ContextVar("thesis_exact_display", default=False)          # R03-33: a spec/3 page shows every value exactly (no 3-decimal rounding)


def exact_display(on: bool):
    """Context for rendering results of a full exact (spec/3) question: _n() then shows exact values (_nx)."""
    from contextlib import contextmanager

    @contextmanager
    def _cm():
        tok = _XD.set(bool(on))
        try:
            yield
        finally:
            _XD.reset(tok)
    return _cm()


def _nx(v, lang):
    """R03-33: an exact-2 value as displayed: a decimal with every stated digit; a rational 'p/q' with a 10-significant-digit approximation
    marked ≈ (display only; never read back)."""
    if v is None:
        return K.t("unavailable", lang)
    if w.is_rational_str(v):
        f = w.q(v)
        with localcontext() as c_:
            c_.prec = 10
            ap = D(f.numerator) / D(f.denominator)
        s_ = format(ap, ",f") if ap != 0 else "0"
        return f"{v} (≈ {K.fr_numbers(s_) if lang == 'fr' else s_})"
    return _n_exact(v, lang)


def _n(v, lang, n=3):
    if _XD.get():
        return _nx(v, lang)
    return K.num(v, lang, n) if v is not None else K.t("unavailable", lang)


_n_legacy = _n


def _n_exact(v, lang):
    """R03-32: an exact amount shown with every stated decimal (at least three); display only."""
    if v is None:
        return K.t("unavailable", lang)
    if w.is_rational_str(v):                                                   # R03-33: an exact fraction is shown as such
        return _nx(v, lang)
    try:
        places = max(3, -D(str(v)).normalize().as_tuple().exponent)
    except Exception:                                   # noqa: BLE001
        return str(v)
    return K.num(v, lang, places)


PREC_NOTE = {"full": {"en": "Calculation: full exact (thesis spec/3): the annual cash that feeds this check, its allocation and the dated plan are calculated and recorded without rounding.",
                      "fr": "Calcul : exact complet (thesis spec/3) : la trésorerie annuelle qui alimente ce contrôle, sa répartition et le plan daté sont calculés et enregistrés sans arrondi."},
             "scale": {"en": "The allocated opening cash has no terminating decimal (it is an exact fraction); the dated plan engine ran every amount multiplied by {k} and each money result is divided back exactly.",
                       "fr": "La trésorerie d’ouverture répartie n’a pas de décimale finie (c’est une fraction exacte) ; le moteur du plan daté a calculé chaque montant multiplié par {k} et chaque résultat monétaire est redivisé exactement."},
             "exact": {"en": "Calculation: dated-only exact (thesis spec/2, dated plan semantics/4): the payment-date check is calculated without rounding, but the annual period cash that feeds it uses 6 decimals of the case unit.",
                       "fr": "Calcul : exact pour le contrôle daté uniquement (thesis spec/2, plan daté sémantique/4) : le contrôle à la date de paiement est calculé sans arrondi, mais la trésorerie annuelle qui l’alimente utilise 6 décimales de l’unité du dossier."},
             "legacy": {"en": "Calculation: legacy precision as recorded (thesis spec/1): the dated plan wrote amounts to 6 decimals of the case unit (one dollar in USD millions); this result is not relabelled exact.",
                        "fr": "Calcul : précision historique telle qu’enregistrée (thesis spec/1) : le plan daté a écrit les montants à 6 décimales de l’unité du dossier (un dollar en millions de USD) ; ce résultat n’est pas présenté comme exact."},
             "differs": {"en": "The full exact calculation (spec/3) of the same inputs gives a different answer: {s}, unpaid at the due date {u}. The recorded answer above is kept; a new version under the full exact contract is an explicit opt-in (revise the question and tick the box).",
                         "fr": "Le calcul exact complet (spec/3) des mêmes données donne une autre réponse : {s}, impayé à l’échéance {u}. La réponse enregistrée ci-dessus est conservée ; une nouvelle version selon le contrat exact complet est sur option (révisez la question et cochez la case)."}}


def _qtext(s, lang):
    return tr(s, lang)


def store_for(desk):
    return T.ThesisStore(desk.root / "theses")


def theses_for(desk, tkr) -> list[str]:
    st = store_for(desk); latest = {}
    for r in st.records():                                                 # R0339-IR-02: listing reads which company a question is about; only the question that is
        latest[r["thesis_id"]] = r                                         # opened is verified (digest, version), so one unsupported or damaged record of another
    return [i for i in st.ids() if ((latest.get(i) or {}).get("spec") or {}).get("entity") == tkr]      # question never refuses every company's pages


def load(desk, tkr, q):
    st = store_for(desk); ids = theses_for(desk, tkr)
    if not ids:
        return None
    tid = (q.get("tid", [""])[0] or ids[0])
    if tid not in ids:
        raise DeltaRefusal("DESK", "no such thesis for this company")
    v = q.get("v", [""])[0]
    if v and not v.isdecimal():                          # R03-45 lead (ZG-D12): a version that is not a number is refused like a missing one, never read as the latest
        raise DeltaRefusal("THESIS", f"{tid}: no version given as a whole number")
    rec = st.get(tid, int(v) if v.isdecimal() else None)
    return st, tid, rec, st.case(rec["spec"]["case"]["digest"])


def edited(spec, q):
    """GET preview edits: threshold, through, operator. Returns (spec, changed?)."""
    g = lambda k: (q.get(k, [""])[0] or "").strip()
    s = copy.deepcopy(spec); ch = False
    for k, f in (("thr", "threshold"), ("thru", "through"), ("top", "operator")):
        if g(k) and g(k) != str(spec.get(f)):
            s[f] = g(k); ch = True
    if ch:
        s["version"] = spec.get("version"); s["parent_digest"] = spec.get("spec_digest"); s.pop("spec_digest", None); s["status"] = "UNSAVED_EDIT"
        s["spec_digest"] = T.spec_digest(s)
    return s, ch


def _question_links(tkr, tid, rec, spec, lang) -> str:
    """Links from a result to the question editor and the rest of the connected research path. Reads only."""
    e = K.esc; L_ = {"en": ("Ask another question →", "Revise this draft →", "Inspect cash restrictions →", "What to research next →"), "fr": ("Poser une autre question →", "Réviser ce brouillon →", "Inspecter les restrictions de trésorerie →", "Quoi chercher ensuite →")}["fr" if lang == "fr" else "en"]
    back = f"/thesis?company={tkr}&tid={tid}&v={rec['version']}&lang={lang}"
    bits = [f'<a href="{e(K.href("/question", lang, {"company": tkr, "back": back}))}">{e(L_[0])}</a>']
    if tid.startswith("Q-"):
        bits.append(f'<a href="{e(K.href("/question", lang, {"tid": tid, "v": rec["version"], "back": back}))}">{e(L_[1])}</a>')
    if T.spec_full(spec):
        bits.append(f'<a href="{e(K.href("/question/inverse", lang, {"tid": tid, "v": rec["version"]}))}">{e("Ce qui doit changer →" if lang == "fr" else "What must change →")}</a>')
    bits.append(f'<a href="{e(K.href("/thesis/evidence", lang, {"company": tkr, "tid": tid, "v": rec["version"]}))}">{e("Éléments de preuve" if lang == "fr" else "Evidence")}</a>')
    bits.append(f'<a href="{e(K.href("/thesis/trace", lang, {"company": tkr, "tid": tid, "v": rec["version"]}))}">{e(L_[2])}</a>')
    bits.append(f'<a href="{e(K.href("/thesis/priority", lang, {"company": tkr, "tid": tid, "v": rec["version"]}))}">{e(L_[3])}</a>')
    brief_lbl = "Note de recherche →" if lang == "fr" else "Research brief →"; board_lbl = "Tableau de comparaison →" if lang == "fr" else "Comparison board →"
    bits.append(f'<a href="{e(K.href("/thesis/brief", lang, {"company": tkr, "tid": tid, "v": rec["version"]}))}">{e(brief_lbl)}</a>')
    bits.append(f'<a href="{e(K.href("/review/board", lang, {"c1": tid + ".v" + str(rec["version"])}))}">{e(board_lbl)}</a>')
    return '<p class="noprint">' + " · ".join(bits) + "</p>"


CT = {"FULL_EXACT": {"en": "Calculation contract: full exact (thesis spec/3, {p}). The annual period engine, every period margin, release timing, the payment-date check, the explanation, the tested grid, the reverse solve and the comparisons are calculated without rounding; a value with no terminating decimal is kept as an exact fraction (shown p/q with an approximation marked ≈).",
                      "fr": "Contrat de calcul : exact complet (thesis spec/3, {p}). Le calcul annuel par période, chaque marge, le calendrier des déblocages, le contrôle à la date de paiement, l’explication, la grille testée, la résolution inverse et les comparaisons sont calculés sans arrondi ; une valeur sans décimale finie est conservée comme fraction exacte (affichée p/q avec une approximation marquée ≈)."},
      "DATED_ONLY_EXACT": {"en": "Calculation contract: dated-only exact (thesis spec/2, as recorded). Limit: {l}.", "fr": "Contrat de calcul : exact pour le contrôle daté uniquement (thesis spec/2, tel qu’enregistré). Limite : le calcul annuel par période qui alimente le contrôle, et chaque marge de période, utilisent 6 décimales de l’unité du dossier."},
      "LEGACY": {"en": "Calculation contract: legacy precision (thesis spec/1, as recorded). Limit: {l}.", "fr": "Contrat de calcul : précision historique (thesis spec/1, telle qu’enregistrée). Limite : le calcul annuel et le contrôle daté utilisent 6 décimales de l’unité du dossier (un dollar en millions de USD)."},
      "shadow": {"en": "The full exact calculation (spec/3) of these same inputs gives a different conclusion: {s} · {b} · margin {m}. The recorded answer above is kept and is not relabelled; a new version under the full exact contract is an explicit opt-in (revise the question and tick the box).",
                 "fr": "Le calcul exact complet (spec/3) de ces mêmes données donne une autre conclusion : {s} · {b} · marge {m}. La réponse enregistrée ci-dessus est conservée et n’est pas présentée comme exacte ; une nouvelle version selon le contrat exact complet est sur option (révisez la question et cochez la case)."},
      "scale": {"en": "This recorded per-share answer is not a valid current answer.", "fr": "Cette réponse par action enregistrée n’est pas une réponse valable aujourd’hui."},
      "same": {"en": "The full exact calculation (spec/3) of these same inputs gives the same conclusion and the same period margins.", "fr": "Le calcul exact complet (spec/3) de ces mêmes données donne la même conclusion et les mêmes marges de période."}}


def contract_html(spec, case, ev, lang) -> str:
    """R03-33: the question's calculation contract, its limit, and (for a recorded legacy or dated-only question) the display-only full exact comparison."""
    e = K.esc; c = T.contract_of(spec); L_ = lang if lang == "fr" else "en"
    lim = T.scale_limited(spec, case)
    o = [f'<p class="flash" role="alert" data-scale-limited="1"><strong>{e(CT["scale"][L_])}</strong> {e(K.tr_refusal(lim, lang))}</p>'] if lim else []
    o += [f'<p class="mut" data-contract="{e(c)}" data-precision="{e(w.PRECISION_FULL if c == "FULL_EXACT" else (w.PRECISION_LEGACY if c == "LEGACY" else "DATED_ONLY_EXACT"))}">'
         f'{e(CT[c][L_].format(p=w.PRECISION_FULL, l=T.CONTRACT_LIMITS.get(c, "")))}</p>']
    if c != "FULL_EXACT":
        sh = T.full_shadow(spec, case, ev)
        if sh and sh.get("differs"):
            with exact_display(True):
                o.append(f'<p class="chg" data-full-exact-differs="{e(sh["status"])}:{e(str(sh.get("binding_margin")))}"><strong>{e(CT["shadow"][L_].format(s=x(sh["status"], lang), b=sh.get("binding_period") or "—", m=_nx(sh.get("binding_margin"), lang)))}</strong></p>')
        elif sh and sh.get("differs") is False:
            o.append(f'<p class="mut" data-full-exact-differs="NONE">{e(CT["same"][L_])}</p>')
    return "".join(o)


def v_thesis(desk, lang, tkr, q, csrf=None) -> bytes:
    tok = _XD.set(False)
    try:
        return _v_thesis(desk, lang, tkr, q, csrf)
    finally:
        _XD.reset(tok)


SAVED = {"en": {"new": "Saved: {tid} v{v} is a draft. Nothing was approved.", "same": "Already saved: this form was sent again, so the draft saved earlier ({tid} v{v}) is shown. Nothing new was written.",
                "in": "It is in the project “{name}”.", "back": "Back to the project", "notin": "This version is not in the project the link names; open the project to see what it holds."},
         "fr": {"new": "Enregistré : {tid} v{v} est un brouillon. Rien n’a été approuvé.", "same": "Déjà enregistré : ce formulaire a été envoyé de nouveau ; le brouillon enregistré plus tôt ({tid} v{v}) est affiché. Rien de nouveau n’a été écrit.",
                "in": "Il fait partie du projet « {name} ».", "back": "Retour au projet", "notin": "Cette version ne fait pas partie du projet nommé par le lien ; ouvrez le projet pour voir ce qu’il contient."}}


def saved_html(desk, q, tid, rec, lang) -> str:
    """R03-48 wj (R0348-WJ-QSAVE-01): after a question is saved (save_post adds saved=1, or saved=same for a form sent again) the page says so
    and, when it was asked from a project, links back to that project. The project is read, never trusted from the link: a version that is
    not a member of the named project gets no 'it is in the project' line. Display only; nothing is written."""
    e = K.esc; L_ = "fr" if lang == "fr" else "en"; T_ = SAVED[L_]
    g = lambda k: ((q.get(k) or [""])[0] or "").strip() if isinstance(q.get(k), list) else (q.get(k) or "")
    sv, pid = g("saved"), g("pid"); o = []
    if sv in ("1", "same"):
        o.append(f'<p class="flash" role="status" data-saved-question="{e(tid)}@{e(rec["version"])}" data-saved-kind="{"NEW" if sv == "1" else "RESENT"}">{e(T_["new" if sv == "1" else "same"].format(tid=tid, v=rec["version"]))}')
    if pid:
        from v9.delta import rproject as P
        try:
            prj = P.get(desk, pid)
        except DeltaRefusal:
            prj = None
        member = prj is not None and any(m.get("kind") == "QUESTION" and m.get("id") == tid and m.get("rev") in (rec["version"], None) for m in prj["body"]["members"])
        if prj is not None:
            o.append(("" if o else '<p data-project-context="1">') + (f' {e(T_["in"].format(name=prj.get("name") or pid))}' if member else f' {e(T_["notin"])}')
                     + f' <a data-back-project="{e(pid)}" href="{e(K.href("/project", lang, {"pid": pid}))}">{e(T_["back"])}</a>')
    return ("".join(o) + "</p>") if o else ""


def _v_thesis(desk, lang, tkr, q, csrf=None) -> bytes:
    ANN_ROOT["path"] = desk.root / "theses" / "annotations"
    got = load(desk, tkr, q)
    if got is None:
        return K.shell(lang, f"{tkr} — {K.t('thesis', lang)}", "thesis", f"<p>{K.esc(x('none', lang))}</p>", q, tkr)
    st, tid, rec, case = got
    spec, ch = edited(rec["spec"], q)
    res = T.run_thesis(spec, case, lang=lang)
    a = T.engine_assumptions(spec); ev = T.evaluate(spec, case, a)
    b = res["base"]; ccy = spec["currency"]; e = K.esc
    _XD.set(T.spec_full(spec))                                                    # R03-33: a spec/3 question's values are displayed exactly
    unit = unit_label(spec, lang)
    q_ = spec.get("question") or {}
    out = [f'<p class="banner">{e(x("draft", lang))}</p>']
    if ch:
        out.append(f'<p class="flash" role="status">{e(x("unsaved", lang))}</p>')
    out.append(saved_html(desk, q, tid, rec, lang))
    out.append(f'<section aria-labelledby="h-q"><h2 id="h-q">{e(K.L(q_, lang) or spec.get("text") or tid)}</h2>')
    head = {"HOLDS": x("holds", lang), "FAILS": x("fails", lang), "UNRESOLVED": x("unres", lang)}[b["status"]]
    m = b["binding_margin"]; mabs = (_n(w.xs(abs(w.q(m))), lang) if T.spec_full(spec) else _n(str(abs(D(m))), lang)) if m is not None else None
    thr = f"{_n(spec['threshold'], lang)} {unit}" if spec["template"] == "funds_cover" else f"{_n(spec['threshold'], lang)} {ccy}"
    if b["status"] == "UNRESOLVED":
        line = x("a_unres", lang).format(miss=miss_text(b["missing"], lang))
    elif spec["template"] == "funds_cover":
        line = (x("a_holds", lang) if b["status"] == "HOLDS" else x("a_fails", lang)).format(op=OPS[lang if lang == "fr" else "en"][spec["operator"]], thr=thr, f=spec["from"], t=spec["through"],
                                                                                              b=b["binding_period"], m=f"{mabs} {unit}")
    else:
        row = b["periods"][0]
        line = (x("a_cps_holds", lang) if b["status"] == "HOLDS" else x("a_cps_fails", lang)).format(t=spec["through"], v=_n(row["value"], lang, 4), ccy=ccy, op=OPS[lang if lang == "fr" else "en"][spec["operator"]],
                                                                                                     thr=thr, m=f"{mabs} {ccy}")
    plabels = [f'{p_["key"]} = {K.L(p_["label"], lang)}' for p_ in case["periods"] if isinstance(p_.get("label"), dict) and spec["from"] <= p_["key"] <= spec["through"] and K.L(p_["label"], lang) != p_["key"]]
    if plabels:
        line += " (" + "; ".join(plabels) + ")"
    cpl = {c_["id"]: tr(c_.get("label"), lang) for c_ in ev.get("checkpoints", [])}
    if b["binding_period"] in cpl:                       # a dated checkpoint: "At <date>" rather than "In <period>"
        line = line.replace(("En " if lang == "fr" else "In ") + b["binding_period"], ("À la " if lang == "fr" else "At the ") + cpl[b["binding_period"]], 1)
    cls = "chg" if b["status"] != "HOLDS" else ""
    out.append(f'<p><span class="tag">{e(head)}</span></p><p class="{cls}" style="font-size:1.15em">{e(line)}</p>')
    try:                                                                          # R03-45 zd (order §14): the controlling assumption, first (derived; nothing saved)
        from v9.delta import thesis_control as TCTL
        _c = TCTL.controls(spec, case)
        out.append(TCTL.html(_c, lang, lambda v: _n(v, lang), why=None if _c else TCTL.why_none(spec, case)))   # R03-45 lead (ZG-D11)
    except DeltaRefusal:
        pass
    out.append(contract_html(spec, case, ev, lang))
    if spec.get("inverse_witness"):
        from v9.delta import qinverse_view as QIV
        out.append(QIV.witness_html(spec, case, lang, desk))
    if spec.get("coverage_scope"):
        out.append(f'<p class="mut">{e(tr(spec["coverage_scope"], lang))}</p>')
    if any(o.get("origin") == "CUSTOMER_INPUT" and "demonstration" in str(o.get("note", "")) for o in spec.get("origins", [])):
        out.append(f'<p class="banner">{e(x("cond_demo", lang))}</p>')
    _shadow = T.exact_shadow(spec, case, ev)                                     # R03-32: display only; the recorded answer is unchanged
    for c_ in ev.get("checkpoints", []):
        dated_s = ", ".join(str(d_["label"]) + " " + _n(d_["amount"], lang) for d_ in c_["dated_payments"])
        if c_.get("dated"):                                                      # R03-28 W03: dated receipts, read from the dated plan engine
            pe = next((p_ for p_ in b["periods"] if p_["period"] == spec["through"]), {})
            out.append(dated_html(dict(c_, exact_differs=_shadow.get(c_["id"])), lang, unit, desk=desk, period_end=pe.get("value"), pid_hint=q.get("pid", [""])[0] if isinstance(q, dict) else ""))
            out.append(derived_follow_html(desk, lang, tkr, tid, rec["version"], c_["dated"]))
        rows_ = [[e(f'{tr(p_["profile"], lang)} · {x("und_before", lang) if p_["undated_before"] else x("und_after", lang)}'), e(_n(p_["cash_at"], lang)), e(x("UNRESOLVED" if p_["holds"] is None else ("HOLDS" if p_["holds"] else "FAILS"), lang))] for p_ in c_["profiles"]]
        out.append(K.table(f'{x("cp_title", lang)}{_frtypo.colon(lang)} {tr(c_.get("label"), lang)} ({unit})', [x("cp_profile", lang), x("cp_cash", lang), x("status", lang)], rows_) +
                   f'<p class="mut">{e(x("cp_note", lang).format(prev=_n(c_["previous_period_end"], lang), dated=dated_s))} '
                   f'{e(x("cp_sens", lang) if c_["timing_sensitive"] else (x("cp_allfail", lang) if not any(p_["holds"] for p_ in c_["profiles"]) else x("cp_allhold", lang)))}</p>')
    wf = ev["_res"]["waterfall"].get(spec["through"], {}); accy = (ev["_res"].get("accounts") or {}).get("by_year", {}).get(spec["through"], {})
    sc_ = T.share_scale(case, spec) if T.spec_full(spec) else (1, 1) if w.scale_problem(case) is None else None      # R03-36: recorded arithmetic converts no scale
    if sc_ is not None and T.conversion_scale_conflict(case, ev["_res"], spec["through"]):
        sc_ = None
    if wf.get("closing_usable_cash") is not None and wf.get("shares_period_end") and w.num(wf["shares_period_end"]) != 0 and sc_ is not None:     # R0327-SHARES-01: no ratio over zero shares
        cps = (w.q(wf["closing_usable_cash"]) * sc_[0] / (w.q(wf["shares_period_end"]) * sc_[1])) if T.spec_full(spec) else D(wf["closing_usable_cash"]) / D(wf["shares_period_end"])
        cash_s = _n(wf["closing_usable_cash"], lang) + " " + unit
        res_s = (_n(accy.get("reserved_not_available_elsewhere"), lang) + " " + unit) if accy else K.t("unavailable", lang)
        neg = (" " + x("neg_ps", lang)) if cps < 0 else ""
        cl = K.share_words(x("c_line", lang), case, lang).format(t=spec["through"], cash=cash_s, sh=_n(wf["shares_period_end"], lang), cps=_n(w.xs(cps) if T.spec_full(spec) else str(cps), lang, 4), ccy=ccy, res=res_s)
        out.append(f'<h3>{e(x("conseq", lang))}</h3><p>{e(cl + neg)}</p>')
    from v9.delta import canada_view as _cv
    held = _cv.held_in(desk, tkr)
    if held:
        out.append(f'<h3>{e(x("held", lang))}</h3><ul>' + "".join(f'<li><a href="{e(K.href("/canada/etf", lang, {"t": l["fund"]}))}">{e(l["fund"])}</a>: {e(K.num(l["weight"], lang, 2))}% '
                   f'({e(l["as_of"])}, {e(x("h_complete", lang) if l["completeness"] == "COMPLETE" else x("h_partial", lang))}{e(_cv.basis_label(l, lang))})</li>' for l in held) + f'</ul><p class="mut">{e(x("h_note", lang))}</p>')
    out.append(_question_links(tkr, tid, rec, spec, lang))
    if not ch:                                                                    # R03-38 W04: a failed or undecided saved question links to its next steps
        from v9.delta import qinverse_view as _QIV
        out.append(_QIV.journey_html(tkr, tid, rec["version"], spec, b["status"], lang, grid_witness=bool((res.get("search") or {}).get("witness"))))
    out.append("</section>")
    # what breaks it / restores it
    out.append(f'<section aria-labelledby="h-b"><h2 id="h-b">{e(x("breaks", lang) if b["status"] == "HOLDS" else x("restores", lang))}</h2>')
    ms = res.get("minimal_sets") or {}; alts = {a_["name"]: tr(a_["label"], lang) for a_ in spec.get("alternatives", [])}
    if ms.get("minimal_sets"):
        out.append(f'<p>{e(x("minimal", lang))}{_frtypo.colon(lang)}</p><ul class="c">' + "".join(
            f'<li><strong>{e(" + ".join(alts.get(n, n) for n in sset))}</strong> → {e(_n(next((o["binding_margin"] for o in ms["evaluated"] if o["set"] == sset), None), lang))} {e(unit)}</li>' for sset in ms["minimal_sets"]) +
            f'</ul><p class="mut">{e(x("m_note", lang))}</p>')
    for s_ in res.get("solve") or []:
        lab = tr(s_.get("label"), lang) or s_.get("path")
        if s_["status"] == "SOLVED_EXACT_AND_VERIFIED":
            req = _n(s_["required"], lang) + " " + unit
            out.append(f'<p>{e(x("solved", lang).format(label=lab, req=req))}</p>')
        elif s_["status"] == "NOT_FEASIBLE_WITHIN_DOMAIN":
            ub = _n(s_["upper_bound"], lang) + " " + unit; sh_ = _n(s_["shortfall_at_upper_bound"], lang) + " " + unit
            out.append(f'<p>{e(x("infeasible", lang).format(label=lab, ub=ub, sh=sh_))}</p>')
        else:
            out.append(f'<p class="mut">{e(x("unsupported", lang).format(label=lab, st=s_["status"]))}</p>')
    if spec.get("no_contractual_alternative"):
        out.append(f'<p class="mut">{e(tr(spec["no_contractual_alternative"], lang))}</p>')
    sr = res["search"]
    if sr.get("tested"):
        out.append(f'<p data-search="{e(sr["status"])}:{sr["failing"]}/{sr["tested"]}">{e(x("grid", lang).format(failing=sr["failing"], tested=sr["tested"], passing=sr["passing"]))}</p>')
        out.append(f'<p class="mut">{e(x("tested_ranges", lang))}{_frtypo.colon(lang)} ' + _frtypo.sep(lang).join(f'{e(_stress_label(ax["label"], lang))}{_frtypo.colon(lang)} {e(", ".join(_n(v, lang) for v in ax["values"]))}' for ax in sr["axes"]) + f' — {e(x("fixed", lang))}.</p>')   # R03-52 xj
        if sr.get("witness") and sr["witness"]["first"]["result_digest"] == b["result_digest"]:
            out.append(f'<p>{e(x("witness_base", lang))}</p>')
        elif sr.get("witness"):
            wi = sr["witness"]["first"]
            out.append(f'<p data-witness-margin="{e(str(wi["binding_margin"]))}">{e(x("witness", lang))}{_frtypo.colon(lang)} ' + ", ".join(f'{e(tr(next(ax["label"] for ax in sr["axes"] if ax["name"] == k), lang))} = {e(_n(v, lang))}' for k, v in wi["point"].items()) +
                       f' → {e(cpl.get(wi["binding_period"], wi["binding_period"]))}: {e(_n(wi["binding_margin"], lang))} {e(unit)}</p>')
    out.append("</section>")
    from v9.delta import stress_view as _sv
    out.append(_sv.section(desk, tid, rec, spec, case, q, lang, csrf=csrf, keep=dict({"company": tkr, "tid": tid, "v": str(rec["version"])}, **({"thr": spec["threshold"], "thru": spec["through"], "top": spec["operator"]} if ch else {}))))
    out.append(_releases(case, ev, unit, lang, spec))
    br = case.get("capital_bridge")
    if br:
        out.append(f'<section aria-labelledby="h-br"><h2 id="h-br">{e(x("bridge", lang))}</h2>' + K.table(x("bridge", lang), [x("br_measure", lang), x("value", lang), x("period", lang), x("status", lang), x("br_treat", lang)],
                   [[e(tr(r_["measure"], lang)), e(_n(r_["value"], lang)), e(r_["period"]), e(tr(r_["status"], lang)), e(f'{tr(r_["treatment"], lang)} — {x("br_inc", lang)} : {tr(r_["includes"], lang)} ; {x("br_exc", lang)} : {tr(r_["excludes"], lang) or "—"}' if lang == "fr" else f'{r_["treatment"]} — includes: {r_["includes"]}; excludes: {r_["excludes"]}')] for r_ in br["rows"]], numeric_from=1) +
                   f'<p class="mut">{e(x("br_unrec", lang))}{_frtypo.colon(lang)} ' + "; ".join(e(tr(v_, lang)) for v_ in br["unreconciled"].values()) + f'</p><p class="mut">{e(x("br_note", lang))}</p></section>')
    # next evidence
    qrows = res["queue"]["queue"]
    from v9.delta import review_view as _RVV
    reviewed = tid in _RVV.THESES and rec.get("version") == st.get(tid)["version"]          # review records exist for the current version of these theses
    out.append(f'<section aria-labelledby="h-n"><h2 id="h-n">{e(x("next", lang))}</h2><ol>')
    for r in qrows:
        if r.get("queue") == "RESOLVED":
            continue
        rec_href = K.href("/review/workspace", lang, {"matter": _RVV.R.matter_id(spec["entity"], r.get("id", ""))})
        rec_link = f' · <a href="{e(rec_href)}">{e(x("review_rec", lang))}</a>' if reviewed and "+" not in str(r.get("id", "")) else ""
        if r.get("queue") == "UNRESOLVED_RANGE_UNKNOWN":
            out.append(f'<li>{e(_qtext(r["question"], lang))} <span class="tag">{e(x("range_unknown", lang))}</span><br><span class="mut">{e(x("seek", lang))}{_frtypo.colon(lang)} {e(tr(r.get("source_to_seek"), lang))}</span>{rec_link}</li>'); continue
        sw = x("switch", lang) if r.get("can_switch_condition") else x("noswitch", lang)
        cands = _frtypo.sep(lang).join(f'{e(tr(c["candidate"], lang))}{_frtypo.colon(lang)} {e(_n(c.get("binding_margin"), lang))}' for c in r.get("candidates", []))   # R03-52 xj (FRTXT-01)
        tie = f' · {"ex aequo avec" if lang == "fr" else "ties"}{_frtypo.colon(lang)} {e(", ".join(r["tied_with"]))}' if r.get("tied_with") else ""
        unav = f' <span class="tag">{e(x("src_unav", lang))}</span>' if r.get("queue") == "SOURCE_UNAVAILABLE" else ""
        out.append(f'<li><strong>{e(_qtext(r["question"], lang))}</strong> — {e(sw)}{_frtypo.sep(lang)}{e(x("swing", lang))} {e(_n(r.get("modeled_swing"), lang))} {e(unit)}{tie}{unav}<br>'
                   f'<span class="mut">{cands}</span><br><span class="mut">{e(x("seek", lang))}{_frtypo.colon(lang)} {e(tr(r.get("source_to_seek"), lang))} · {e(x("resolves", lang))}{_frtypo.colon(lang)} {e(tr(r.get("resolves_when"), lang))}</span>{rec_link}</li>')
    out.append("</ol>")
    if reviewed and sum(1 for u_ in spec.get("unknowns", []) if len(u_.get("candidates", [])) > 1):
        out.append(f'<p><a href="{e(K.href("/review/compare", lang, {"tid": tid}))}">{e(x("compare_readings", lang))}</a></p>')
    done = [r for r in qrows if r.get("queue") == "RESOLVED"]
    for r in done:
        rz = r.get("resolution") or {}
        out.append(f'<p class="mut">{e(x("resolved", lang))}{_frtypo.colon(lang)} {e(_qtext(r["question"], lang))} → {e(tr(rz.get("candidate"), lang))} — “{e(_orig(rz.get("quote"), lang))}” ({e(rz.get("url"))}, {e(rz.get("available_at"))})</p>')
    out.append(f'<p class="mut">{e(tr(res["queue"]["note"], lang))}</p></section>')
    # what changed (C6)
    par, note = None, None
    rv = case.get("revision") or {}; corr = rv.get("kind") == "CORRECTION_SAME_CUTOFF"
    if not ch:                                            # nearest earlier journal version with an earlier information cutoff,
        vers = [st.get(tid, vv) for vv in range(rec["version"] - 1, 0, -1)]   # or, for a same-cutoff correction, the version bound to the corrected case
        if corr:
            par = next((c_ for c_ in vers if c_["spec"]["case"].get("version") == rv.get("corrects_version")), None)
            corr = par is not None                         # this thesis has no version on the corrected case: compare information sets instead
        if not corr:
            for cand in vers:
                if cand["spec"]["case"].get("as_of") != rec["spec"]["case"].get("as_of"):
                    par = cand; break
                note = cand["spec"].get("rebind_note") or note
        note = rec["spec"].get("rebind_note") if note is None else note
        if corr:                                          # bilingual revision text replaces the English-only rebind note
            note = tr({k: rv.get(k) for k in ("en", "fr")}, lang) + " " + tr(rv.get("changes"), lang)
    if par:
        try:
            pc = st.case(par["spec"]["case"]["digest"]); ps = copy.deepcopy(par["spec"])
            for k_ in ("template", "operator", "threshold", "from", "through", "share_basis"):       # same condition: the delta is the evidence change only
                if k_ in spec:
                    ps[k_] = spec[k_]
            ps.pop("spec_digest", None)
            if spec.get("from") not in [p_["key"] for p_ in pc["periods"]]:
                ps["from"] = par["spec"]["from"]                     # the first period differs by key (e.g. 2026H2 vs 2026Q4), not by its end date
            old = T.run_thesis(ps, pc, lang=lang); cmp_ = T.compare_runs(old, res, pc, case)
            rows = [[e(r_["period"]), e(_n(r_["old"], lang)), e(_n(r_["new"], lang)), e(_n(r_["delta"], lang))] for r_ in cmp_["periods"]]
            out.append(f'<section aria-labelledby="h-c"><h2 id="h-c">{e(x("corr" if corr else "changed", lang))}</h2><p>{e(tr(note, lang))}</p>' +
                       K.table(f'{x("margin", lang)} ({unit})', [x("year", lang), x("old", lang), x("new", lang), x("delta", lang)], rows) +
                       (f'<p>{e(x("minimal", lang))}{_frtypo.colon(lang)} {e(x("old", lang))} {e(" | ".join(" + ".join(alts.get(n, n) for n in s0) for s0 in (cmp_["old_minimal_sets"] or [])) or "—")}; '
                       f'{e(x("new", lang))} {e(" | ".join(" + ".join(alts.get(n, n) for n in s0) for s0 in (cmp_["new_minimal_sets"] or [])) or "—")}</p>' if (cmp_["old_minimal_sets"] or cmp_["new_minimal_sets"]) else "") +
                       f'<p class="mut">{e(x("corr_same" if corr else "same_cond", lang))}</p>'
                       f'<p class="mut">{e(x("cutoff", lang))}{_frtypo.colon(lang)} {e(x("old", lang))} {e(pc.get("information_cutoff") or pc.get("as_of"))} (v{e(pc.get("version"))}) → {e(x("new", lang))} {e(case.get("information_cutoff") or case.get("as_of"))} (v{e(case.get("version"))})</p></section>')
        except DeltaRefusal as exc:
            out.append(f'{K.refusal_html(exc, lang)}')
    out.append(_replay(desk, tid, rec, unit, lang))
    # edit form
    singles = [p["key"] for p in case["periods"] if p["from"] == p.get("to", p["from"]) and p["key"] in case.get("window_choices", case["window_years"])]
    keepq = {"company": tkr, "tid": tid, "v": str(rec["version"])}
    form = [f'{K.prg_open("/thesis", lang, cls="noprint")}<fieldset><legend>{e(x("edit", lang))}</legend><div class="grid">'] + \
           [f'<input type="hidden" name="{e(k)}" value="{K.esc_exact(v)}">' for k, v in dict(keepq, lang=lang).items()] + \
           [f'<label>{e(x("operator", lang))}<br><select name="top">' + "".join(f'<option value="{K.esc_exact(o)}"{" selected" if spec["operator"] == o else ""}>{e(OPS[lang if lang == "fr" else "en"][o])}</option>' for o in T.OPERATORS) + '</select></label>',
            f'<label>{e(x("threshold", lang).format(unit=unit if spec["template"] == "funds_cover" else ccy))}<br><input name="thr" inputmode="decimal" value="{K.esc_exact(spec["threshold"])}"></label>',
            f'<label>{e(x("through", lang))}<br><select name="thru">' + "".join(f'<option{" selected" if y == spec["through"] else ""}>{e(y)}</option>' for y in singles if y >= spec["from"]) + '</select></label>',
            f'</div><p><button type="submit">{e(x("run", lang))}</button></p></fieldset></form>']
    if ch and csrf:
        form.append(f'<form method="post" action="/thesis/save?lang={e(lang)}" class="noprint"><input type="hidden" name="csrf" value="{K.esc_exact(csrf)}"><input type="hidden" name="company" value="{K.esc_exact(tkr)}">'
                    f'<input type="hidden" name="tid" value="{K.esc_exact(tid)}"><input type="hidden" name="v" value="{K.esc_exact(rec["version"])}"><input type="hidden" name="thr" value="{K.esc_exact(spec["threshold"])}">'
                    f'<input type="hidden" name="thru" value="{K.esc_exact(spec["through"])}"><input type="hidden" name="top" value="{K.esc_exact(spec["operator"])}"><button class="sec" type="submit">{e(x("save", lang))}</button></form>')
    out += form
    # downloads
    dl = lambda kind: K.href("/thesis/export", lang, dict(keepq, kind=kind, **({"thr": spec["threshold"], "thru": spec["through"], "top": spec["operator"]} if ch else {})))
    links = [("xlsx", x("dl_xlsx", lang)), ("bundle", x("dl_bundle", lang)), ("package", "Paquet de cas portable (hors ligne)" if lang == "fr" else "Portable case package (offline replay)"), ("base", x("dl_base", lang))] + ([("cx", x("dl_cx", lang))] if sr.get("witness") else [])
    from v9.delta import xlupdate as _XL
    try:
        _XL.flows(rec["spec"], case); tpl_why = None                       # template 1 covers this case (one unrestricted account)
    except DeltaRefusal as exc_:
        tpl_why = str(exc_)
    if tpl_why is None:
        wbl = f'<li><a href="{e(K.href("/workbook", lang, {"company": tkr, "tid": tid}))}">{e("Mettre à jour mon classeur (modèle 1)" if lang == "fr" else "Update my workbook (template 1)")}</a></li>'
        wbl += f'<li><a href="{e(K.href("/workbook/template", lang, {"company": tkr, "tid": tid, "v": str(rec["version"])}))}">{e("Nouveau classeur modèle 1 à partir de cette version" if lang == "fr" else "New template-1 workbook from this version")}</a></li>'
    else:                                                                   # say why instead of offering a download that would refuse
        wbl = f'<li class="mut">{e("Le modèle 1 ne couvre pas ce cas (comptes de trésorerie affectés) : utilisez le classeur YUCLAW ci-dessus." if lang == "fr" else "Template 1 does not cover this case (restricted cash accounts): use the YUCLAW workbook above.")}</li>'
    out.append(f'<section class="noprint"><h2>{e(x("downloads", lang))}</h2><ul class="c">' + "".join(f'<li><a href="{e(dl(k))}">{e(lbl)}</a></li>' for k, lbl in links) + wbl + "</ul></section>")
    if rec["version"] > 1:                                                   # R03-10 T3: what changed between this version and the previous one
        out.append(f'<p class="noprint"><a href="{e(K.href("/review/versions", lang, {"tid": tid, "a": rec["version"] - 1, "b": rec["version"]}))}">{e("Ce qui a changé depuis la version précédente, et pourquoi" if lang == "fr" else "What changed since the previous version, and why")}</a></p>')
    others = [i for i in theses_for(desk, tkr) if i != tid]
    if others:
        out.append(f'<p>{e(x("other", lang))}{_frtypo.colon(lang)} ' + " · ".join(f'<a href="{e(K.href("/thesis", lang, {"company": tkr, "tid": i}))}">{e(i)}</a>' for i in others) + "</p>")
    out.append(_details(spec, res, ev, case, lang))
    title = f"{tkr} — {K.t('thesis', lang)}"
    try:
        desk.company(tkr); nav_tkr = tkr                     # company sections exist on the desk
    except DeltaRefusal:
        nav_tkr = None                                       # catalog-only company (e.g. AEM): no brief/scenario links that would 404
    return K.shell(lang, title, "thesis", "".join(out), dict(keepq), nav_tkr)


def _details(spec, res, ev, case, lang) -> str:
    e = K.esc; unit = unit_label(spec, lang); d = [f'<details><summary>{e(x("details", lang))}</summary>']
    rows = [[e(x("entity", lang)), e(spec["entity"])], [e(x("unit", lang)), e(f'{spec["currency"]} · {unit}')], [e(x("period", lang)), e(f'{spec["from"]}–{spec["through"]} ({x("yends", lang)})')],
            [e(x("formula", lang)), e(_frtypo.fr(T.formula(spec, lang)) if lang == "fr" else T.formula(spec, lang))], [e(x("policy", lang)), e(x("policy_v", lang))],
            [e(x("case", lang)), e(" · ".join(str(v_) for v_ in (f'v{spec["case"].get("version")}', spec["case"].get("as_of"), case.get("information_cutoff")) if v_ not in (None, "")))], [e(x("spec", lang)), e(f'v{spec.get("version")} · {spec.get("status")}')]]     # R03-44 yj (YJ-NONE-01): an unrecorded as-of date showed 'None'
    if spec["template"] == "cash_per_share":
        rows.insert(3, [e(x("share_basis", lang)), e(spec.get("share_basis"))])
    if spec.get("threshold_origin"):
        rows.append([e(x("thr_origin", lang)), e(tr(spec["threshold_origin"], lang))])
    d.append(K.table(x("def", lang), ["", ""], rows, numeric_from=9))
    arows = []
    for p, v in T._leaves(spec["base"]):
        o = T._origin_for(spec, p) or {}
        arows.append([e(p), e(json.dumps(v, ensure_ascii=False) if isinstance(v, (list, dict, bool)) else v), e(x(o.get("origin"), lang) if o.get("origin") in X["en"] else o.get("origin")), e(tr(o["note"], lang) if o.get("note") else (_orig(o.get("quote"), lang) if o.get("quote") else o.get("ref")))])
    d.append(K.table(x("assumptions", lang), [x("path", lang), x("value", lang), x("origin", lang), x("note", lang)], arows, numeric_from=9))
    d.append(K.table(f'{x("margin", lang)} ({unit})', [x("year", lang), x("value", lang), x("margin", lang), x("status", lang)],
                     [[e(r["period"]), e(_n(r["value"], lang)), e(_n(r["margin"], lang)), e(x("HOLDS" if r["holds"] else "FAILS", lang) if r["holds"] is not None else x("UNRESOLVED", lang))] for r in res["base"]["periods"]]))
    sr = res["search"]
    if sr.get("rows"):
        axn = [ax["name"] for ax in sr["axes"]]
        d.append(K.table(x("domain", lang), [tr(ax["label"], lang) for ax in sr["axes"]] + [x("status", lang), x("margin", lang)],
                         [[e(_n(r["point"].get(n), lang)) for n in axn] + [e(x(r["status"], lang)), e(_n(r.get("binding_margin"), lang))] for r in sr["rows"]], numeric_from=0))
    ex = res["explanation"]; bp = (ex.get("binding") or {}).get("period")
    prow = []
    for p in ex["pools"]:
        yr = next((y for y in p["years"] if y.get("period") == bp), {})
        prow.append([e(tr(p["label"], lang)), e(tr(p["permitted_use"], lang)), e(_n(yr.get("applied"), lang)), e(tr(yr.get("binding_term") or "", lang)), e(tr(yr.get("pays") or "", lang))])
    d.append(K.table(f'{x("pools", lang)} — {bp}', [x("pool", lang), x("use", lang), x("applied", lang), x("binding_term", lang), ""], prow, numeric_from=9))
    if ex.get("binding"):
        d.append(K.table(f'{x("binding", lang)} — {bp}', [x("payment", lang), x("amount", lang), x("clause", lang)],
                         [[e(f'{tr(p["label"], lang)} ({x("ev_" + p["event"], lang) if ("ev_" + p["event"]) in X["en"] else p["event"]}, {p["date"]})'), e(_n(p["amount"], lang)), e(_orig(p["source_clause"], lang) if p.get("source_clause") else "")] for p in ex["binding"]["payments"]], numeric_from=1))
        d.append(f'<p>{e(tr(ex["binding"].get("consequence"), lang))}</p>')
    d.append(f'<p><strong>{e(x("rules", lang))}</strong></p><ul>' + "".join(f"<li>{e(tr(r, lang))}</li>" for r in ex["rules"]) + "</ul>")
    ins = case.get("instruments")
    if ins:
        d.append(K.table(x("instr", lang), [x("series", lang), x("contract", lang), x("rate", lang), x("principal", lang), x("maturity", lang), x("coupon", lang)],
                         [[e(r["series"]), e(tr(r["contract"], lang)), e(K.num(D(r["rate"]) * 100, lang, 2) + " %"), e(_n(r["principal_issued"], lang)), e(r["maturity"]), e(tr(r["coupon"], lang))] for r in ins["reconciliation"]], numeric_from=9))
        bc = ins.get("balance_check") or {}
        d.append(f'<p class="mut">{e(x("recon", lang))} ({e(bc.get("status"))}): {e(tr(bc.get("summary"), lang))}</p>')
    tl = case.get("contractual_timeline")
    if tl:
        d.append(K.table(x("tl", lang).format(y=tl["through"]) + f" ({unit})", [x("date", lang), x("kind", lang), x("series", lang), x("amount", lang)],
                         [[e(r["date"]), e(x("principal" if r["kind"] == "principal" else "coupon_k", lang)), e(r["instrument"]), e(_n(r["amount"], lang, 2))] for r in tl["rows"]], numeric_from=3) +
                 f'<p class="mut">{e(tr(tl.get("note"), lang))} {e(x("not_mod", lang))}{_frtypo.colon(lang)} {e("; ".join(tr(v_, lang) for v_ in tl.get("not_modelled_after_window", [])))}</p>')
    if case.get("sources"):
        d.append(f'<p class="mut">{e(x("src_times", lang))}{_frtypo.colon(lang)} ' + " · ".join(e(f'{s_["title"]} — {x("avail", lang)} {s_["available_at"]}, {x("retr", lang)} {s_["retrieved_at"]}') for s_ in case["sources"]) + "</p>")
    for nc in ex.get("not_cash", []):
        d.append(f'<p class="mut">{e(tr(nc["label"], lang))} — {e(tr(nc["note"], lang))}</p>')
    d.append(f'<p><strong>{e(x("limits", lang))}</strong></p><ul>' + "".join(f"<li>{e(tr(r, lang))}</li>" for r in res["limits"]) + "</ul>")
    d.append(f'<p class="mut">{e(x("calc", lang))} {e(T.now_ts())} · ' + f'{e(x("ids", lang))}{_frtypo.colon(lang)} spec {e(spec.get("spec_digest"))} · case {e(spec["case"].get("digest"))} · engine {e(res["base"]["result_digest"])} · result {e(res["result_digest"])} · cross-check {e(ex["cross_check"])}</p></details>')
    return "".join(d)


def export(desk, lang, tkr, q) -> tuple[bytes, str, str]:
    from v9.delta import thesis_export as XP
    got = load(desk, tkr, q)
    if got is None:
        raise DeltaRefusal("DESK", "no thesis")
    st, tid, rec, case = got
    spec, _ = edited(rec["spec"], q); kind = q.get("kind", [""])[0]
    res = T.run_thesis(spec, case, lang=lang); base = f"{tid}_v{rec['version']}"
    if kind == "xlsx":
        from v9.delta import prep as PRP
        sup = {}
        for c_ in spec.get("checkpoints") or []:                                # X-EXPORT-01: current support of source-cited receipts (existing policy)
            if "receipts" in c_:
                sup.update(receipt_support(desk, c_))
        data = XP.thesis_workbook(spec, res, lang, question={"tid": tid, "version": rec["version"]}, receipt_support=sup, notice_extra=(PRP.banner_text(lang) if PRP.status(desk.root) else None), case=case)
        return (XP.fr_workbook(data) if lang == "fr" else data), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", f"{base}_thesis_{lang.upper()}.xlsx"
    if kind == "bundle":
        return XP.build_bundle(spec, case, res), "application/zip", f"{base}_replay_bundle.zip"
    if kind == "package":
        from v9.delta import package as PK
        return PK.from_desk(desk, tid, version=rec["version"], cell=(q.get("gc", [""])[0] or None)), "application/zip", f"{base}_case_package.zip"
    if kind == "stress":
        from v9.delta import stress_view as _sv
        return _sv.export_bytes(desk, tid, rec, spec, case, q), "application/json", f"{base}_stress_selection.json"
    if kind in ("base", "cx"):
        a = T.engine_assumptions(spec) if kind == "base" else ((res["search"].get("witness") or {}).get("first") or {}).get("assumptions")
        if a is None:
            raise DeltaRefusal("DESK", "no counterexample for this thesis")
        data, _r = XP.witness_workbook(spec, case, a, f"{tid} {kind}", lang)
        data = XP.fr_workbook(data) if lang == "fr" else data
        return data, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", f"{base}_{'base' if kind == 'base' else 'counterexample'}_formulas_{lang.upper()}.xlsx"
    raise DeltaRefusal("DESK", "unknown export")


def save(desk, form) -> dict:
    st = store_for(desk); tid = form.get("tid", ""); tkr = (form.get("company") or "").upper()
    if tid not in theses_for(desk, tkr):
        raise DeltaRefusal("DESK", "no such thesis for this company")
    rec = st.get(tid, int(form["v"]) if str(form.get("v", "")).isdecimal() else None)
    q = {k: [form.get(k, "")] for k in ("thr", "thru", "top")}
    spec, ch = edited(rec["spec"], q)
    if not ch:
        return rec
    case = st.case(spec["case"]["digest"]); spec["status"] = "DRAFT"; spec["version"] = len([r for r in st.records() if r["thesis_id"] == tid]) + 1
    spec.pop("spec_digest", None); T.validate(spec, case)
    return st.save(spec, thesis_id=tid, note="customer edit of the condition (threshold / through / comparison)")

def _release_rows(gates, byid, lang, labels=None):
    """Five columns (period · condition and payment · requested → applied, paid by operations · result · binding prerequisite and the document that could resolve it)."""
    e = K.esc; rows = []
    for g in gates:
        if g["kind"] == "allocation":
            continue
        b = g.get("binding") or {}; c = byid.get(g.get("condition")) or {}
        pre = next((p for p in c.get("prerequisites", []) if p["id"] == b.get("id")), {})
        pay = tr(g.get("affected_payment"), lang)
        for k_, lab in (labels or {}).items():
            pay = pay.replace(k_, lab)
        bind = tr(pre.get("text") or b.get("text"), lang) if b else (f'{x("rel_eff", lang)} {g.get("effective_from")}' if g["status"] == "BLOCKED_NOT_YET_EFFECTIVE" else "—")
        fix = tr(pre.get("resolves_with"), lang) if pre else ""
        rows.append([e(g["period"]), e(_clause(c.get("clause", "—"), lang)) + "<br>" + e(pay),
                     e(f'{_n(g["requested"], lang)} → {_n(g.get("applied", g["allowed"]), lang)}') + "<br>" + e(f'{x("rel_ops", lang)}{_frtypo.colon(lang)} {_n(g.get("paid_by_operations_instead", w_minus(g)), lang)}'),
                     e(x(g["status"], lang)), e(bind) + (f'<br><span class="mut">{e(x("rel_fix", lang))}{_frtypo.colon(lang)} {e(fix)}</span>' if fix else "")])
    return rows


def _clause(c, lang):
    if lang != "fr":
        return c
    import re as _re
    return _re.sub(r"^(.*?) indenture (§\S+)( proviso)?$", lambda m: f"acte {m.group(1)} {m.group(2)}" + (" (réserve)" if m.group(3) else ""), c)


def _releases(case, ev, unit, lang, spec=None) -> str:
    conds = case.get("release_conditions")
    if not conds:
        return ""
    e = K.esc; gates = ev.get("release_gates") or []; byid = {c["id"]: c for c in conds}
    o = [f'<section aria-labelledby="h-rel"><h2 id="h-rel">{e(x("rel", lang))}</h2>']
    used = [g for g in gates if g["kind"] != "allocation"]
    hdr = [x("period", lang), x("rel_cond", lang), f'{x("rel_req", lang)} → {x("rel_applied", lang)}', x("status", lang), x("rel_bind", lang)]
    labels = {a_["key"]: K.L(a_["label"], lang) for a_ in case.get("accounts", [])}
    if used:
        o.append(K.table(f'{x("rel", lang)} ({unit})', hdr, _release_rows(used, byid, lang, labels), numeric_from=9))
    else:
        o.append(f'<p>{e(x("rel_none", lang))}</p>')
        for u in (spec or {}).get("unknowns", []):            # the release questions: each candidate replayed with its gates
            if not any(ch.get("paths", [""])[0] in ("project_release", "transfers", "release_assumptions") for c in u.get("candidates", []) for ch in c.get("changes", [])):
                continue
            items = []
            for c in u["candidates"]:
                a = T.engine_assumptions(spec)
                for ch in c["changes"]:
                    a = T.apply_change(a, ch)
                r = T.evaluate(spec, case, a)
                items.append(f'<li><strong>{e(tr(c["label"], lang))}</strong> → {e(x(r["status"], lang))}, {e(r["binding_period"])}: {e(_n(r["binding_margin"], lang))} {e(unit)}' +
                             (K.table(tr(u["question"], lang), hdr, _release_rows(r["release_gates"], byid, lang, labels), numeric_from=9) if _release_rows(r["release_gates"], byid, lang) else "") + "</li>")
            o.append(f'<p>{e(tr(u["question"], lang))}</p><ul class="c">' + "".join(items) + "</ul>")
    for t_ in ev.get("release_timing") or []:
        later = ", ".join(f'{_n(r["amount"], lang)} {x("from_", lang)} {r["effective_from"]}' for r in t_["releases_later"]) or "—"
        o.append(f'<p class="{"chg" if not t_["holds"] else ""}"><strong>{e(x("rel_time", lang))}</strong>{_frtypo.colon(lang)} {e(x("rel_time_note", lang).format(date=t_["date"], pay=t_["payment"], amt=_n(t_["amount"], lang), cash=_n(t_["cash_at"], lang) + " " + unit, later=later))}</p>')
    o.append(f'<p class="mut">{e(x("rel_note", lang))}</p>')
    crow = [[e(_clause(c["clause"], lang)), e(tr(c["project"], lang)), e(tr(c["eligible_cost"], lang)), e("; ".join(f'{tr(p["text"], lang)} — {x(p["observed"], lang)}' for p in c["prerequisites"]) or "—"),
             e(c["effective"].get("from") or f'+{c["effective"].get("lag_days")} d / {c["effective"].get("after_prerequisite")}'), e(tr(c["cap"], lang)), e(tr(c["observed_status"], lang))] for c in conds]
    af = case_ann(case)
    for an in af:
        o.append(f'<p class="mut"><strong>{e(x("ann", lang))}</strong> ({e(an["condition"])} · {e(an["prerequisite"])}): {e(tr(an["reasoning"], lang))} '
                 + " ".join(e(_orig(ev_["quote"], lang)) for ev_ in an["evidence"]) + f' — {e(x("ann_status", lang))}</p>')
    o.append(f'<details><summary>{e(x("rel_cat", lang))}</summary>' + K.table(x("rel_cat", lang), [x("rel_cond", lang), "Project" if lang != "fr" else "Projet", x("use", lang), x("rel_pre", lang), x("rel_eff", lang), x("rel_cap", lang), x("rel_obs", lang)], crow, numeric_from=9) + "</details></section>")
    return "".join(o)


def w_minus(g):
    if w.full_active() or _XD.get() or w.is_rational_str(g.get("requested")) or w.is_rational_str(g.get("allowed")):
        return w.xdiff(g["requested"], g["allowed"])                           # R03-33: exact
    return str(D(g["requested"]) - D(g["allowed"]))

RPFR = {"Q3 actual cash flows (opening cash 30 Sep 2026 replaces the Q2-based estimate for Jul–Sep)": "flux réels du T3 (la trésorerie au 30 sept. 2026 remplace l’estimation fondée sur le T2 pour juil.–sept.)",
        "operating-cash base (nine-month average instead of six-month)": "base de trésorerie d’exploitation (moyenne sur neuf mois au lieu de six)",
        "capital spending (Q3 guidance remainder; same FY midpoints)": "investissements (reliquat de l’orientation au T3\u00a0; mêmes milieux annuels)", "interest and leases (nine-month rates)": "intérêts et loyers (rythmes sur neuf mois)",
        "distributions and shares (Q4 dividend declared; Sep 30 share count)": "distributions et actions (dividende du T4 déclaré\u00a0; nombre d’actions au 30 sept.)",
        "operating cash before interest": "trésorerie d’exploitation avant intérêts", "interest paid": "intérêts payés", "dividends paid": "dividendes payés", "share buybacks (discretionary; none in the policy)": "rachats d’actions (discrétionnaires\u00a0; aucun dans la politique)",
        "lease repayments": "remboursements de loyers", "other investing and financing flows, taxes timing and FX (not modelled lines)": "autres flux d’investissement et de financement, calendrier des impôts et change (lignes non modélisées)"}


def _replay(desk, tid, rec, unit, lang) -> str:
    f = desk.root / "theses" / "replays" / f"{tid}.json"
    if not f.exists():
        return ""
    r = json.loads(f.read_text()); e = K.esc
    if rec["spec"].get("spec_digest") not in r.get("specs", []):
        return ""
    at = r["attribution"]; ends = sorted(at["total"])
    from v9.delta.i18n_fr import fr as _fr
    lt = (lambda v: RPFR.get(v) or _fr(v)) if lang == "fr" else (lambda v: v)
    rows = [[e(lt(s_["step"]))] + [e(_n(s_["contribution"][k], lang)) for k in ends] for s_ in at["steps"]] + [[e(x("rp_total", lang))] + [e(_n(at["total"][k], lang)) for k in ends]]
    o = [f'<section aria-labelledby="h-rp"><h2 id="h-rp">{e(x("rp", lang))}</h2>' + K.table(f'{x("margin", lang)} ({unit})', [x("rp_step", lang)] + ends, rows, numeric_from=1)]
    b = at["steps"][0].get("breakdown")
    if b:
        o.append(K.table(x("rp_b", lang) + f" ({unit})", [x("rp_line", lang), x("rp_act", lang), x("rp_est", lang), x("delta", lang)],
                         [[e(lt(r_["line"])), e(_n(r_["q3_actual"], lang) if r_["q3_actual"] is not None else "—"), e(_n(r_["q2_basis_estimate"], lang) if r_["q2_basis_estimate"] is not None else "—"), e(_n(r_["difference"], lang))] for r_ in b], numeric_from=1))
    m = r.get("methodology_fix_at_Q3_cutoff") or {}
    cmp_ = r.get("comparison") or {}
    note = e(x("rp_note", lang)) + (f' {e(x("rp_meth", lang))}{_frtypo.colon(lang)} {e(_n(m.get("margin_delta"), lang))} {e(unit)}.' if m else "")
    if cmp_ and not cmp_.get("like_for_like", True):
        note += " " + e("Comparaison non équivalente\u00a0: une partie de l’écart vient du recalage des périodes, pas du dépôt (ligne séparée ci-dessus)." if lang == "fr" else
                        "Not a like-for-like comparison: part of the difference comes from re-basing the periods, not from the filing (separate line above).")
    o.append(f'<p class="mut">{note}</p>' + (f'<p class="mut">{e(x("rp_etf", lang))}</p>' if r.get("etf_note") else "") + "</section>")
    return "".join(o)


def _orig(q, lang):
    """A source excerpt is shown in its original language; in French it is labelled as such, never translated."""
    return f'{x("orig", lang)}\u00a0: «\u00a0{q}\u00a0»' if lang == "fr" else q          # R03-43 xl: as canada_view/events_view; the quotation keeps its bytes


ANN_ROOT = {"path": None}


def case_ann(case) -> list:
    """Sourced analyst drafts kept beside the case (desk/theses/annotations/<ENTITY>.json); display only."""
    root = ANN_ROOT["path"]
    if root is None:
        return []
    f = root / f"{case.get('entity')}.json"
    return json.loads(f.read_text()) if f.exists() else []

# R03-43 xl: French typography (’ and U+00A0 before ; : ! ?) of this module's French display tables; keys, codes and stored records unchanged
from v9.delta import frtypo as _frtypo  # noqa: E402
_frtypo.fr_tables(X, DW, DF, MISS, PREC_NOTE, CT)
