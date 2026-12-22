"""Browser pages for dated funding plans (V10 R03-15 S1/S2). Entered from a saved project ("Funding plans" / "Plans de
financement"). Plain words first; state codes and digests under Technical details. Preview and Cancel write nothing; Save
writes one new version and is refused when the preview is stale or the plan has a newer version. No script: forms and links.
Numbers are typed under a declared locale rule (English 1,234.5; French 1 234,5) and refused when ambiguous, never truncated."""
from __future__ import annotations

import copy
import json

from v9.delta import desk as K, fplan as F, project_view as V, research as R, rproject as P, workspace as w
from v9.delta.contracts import DeltaRefusal

e = K.esc
T = {"en": {"h": "Funding plans", "lead": "A dated plan with several financing actions: which listed payments it can cover, what stays unpaid, how much facility capacity and principal remain, and what happens to the share count. Draft research only: nothing here is a recommendation to borrow, issue or trade.",
            "none": "No funding plan in this project yet.", "plans": "Plans in this project", "new": "New plan", "blank": "Blank plan", "template": "Start from a fictional practice plan", "start": "Open the editor", "edit": "Edit this plan", "versions": "Versions", "label": "Name",
            "basics": "Plan basics", "unit": "Money unit (one currency)", "entity": "Entity basis", "share_class": "Share class", "share_unit": "Share unit", "opening_shares": "Shares before the plan", "asof": "Opening cash as of", "horizon": "Horizon ends",
            "sameday": "Same-day order", "sameday_basis": "Basis of a stated order", "omitted": "Operating uses NOT included (comma-separated)", "next_none": "I checked: no listed obligation after the horizon", "expected": "Run the explicit expected-close scenario",
            "pools": "Opening cash pools", "obligations": "Listed obligations", "receipts": "Listed receipts", "facilities": "Facilities", "instruments": "Instruments", "actions": "Financing actions", "options": "Options for the recovery search (not run in the plan)",
            "id": "Id", "key": "Pool", "amount": "Amount", "uses": "Permitted uses (comma-separated, ANY or UNKNOWN)", "date": "Date", "use": "Use", "currency": "Currency (blank = plan)", "timing": "Timing", "kind": "Kind", "capacity": "Remaining availability", "expiry": "Expiry",
            "confirmed": "Availability confirmed", "rule": "Reborrowing rule (revolving)", "principal": "Principal", "cform": "Conversion term form", "cvalue": "Conversion term", "policy": "Fractional shares", "partial": "Partial settlement permitted", "maturity": "Maturity", "features": "Other contract features (comma-separated)",
            "fee": "Fee (amount)", "feepct": "Fee (% of gross)", "ref": "Facility or instrument", "price": "Issue price per share", "cash": "Cash principal", "share": "Principal converted", "interest": "Cash interest", "basis": "Split basis",
            "add_row": "Add a row", "preview": "Preview", "save": "Save as a new version", "cancel": "Cancel (nothing is saved)", "back_edit": "Back to editing", "prev_h": "Preview — nothing is saved yet", "result": "Result",
            "claim": "What this plan shows", "not_shown": "No coverage statement is shown because:", "limits": "Limits that stay visible", "scope": "Scope", "scen": "Tested scenarios", "obl": "Listed obligations by scenario", "due": "due", "paid": "paid", "unpaid": "unpaid", "state": "outcome",
            "cash_lot": "Cash by permitted use at the end", "arith": "Arithmetic requested-flow balance (not bank cash, not coverage)", "end_cash": "Actual cash at the end", "unpaid_total": "Unpaid listed obligations at the end", "cap": "Facility capacity (dated, whole timeline)", "prin": "Instrument principal (dated ledger)",
            "shares": "Shares", "issued": "new shares", "after": "shares after", "sameday_h": "Payments due on the same day with unknown priority", "kept": "Not run in this plan", "blocked": "Blocked (unresolved)", "problems": "The plan is invalid; nothing was run", "fx": "Foreign-currency items (not converted, not run)",
            "trace": "Dated ledger trace (first scenario)", "compare": "Compare plans", "compare_lead": "Choose up to four plans. Differences are shown only when obligations, horizon, currency, entity and share class agree. No plan is ranked.", "compare_btn": "Compare",
            "recovery": "Smallest tested option sets", "recovery_lead": "Searches the options listed in this plan (at most eight, at most 256 sets), smallest sets first. A set that meets the target can be saved as an ordinary plan.", "target": "Target", "all_listed": "every listed obligation", "search": "Search",
            "set": "Set", "meets": "meets the target", "does_not": "does not meet the target", "invalid": "invalid together", "save_set": "Save this set as a new plan", "brief": "Printable brief", "save_brief": "Save this brief", "saved_briefs": "Saved briefs of this version", "reproduced": "recomputed: same", "differs": "recomputed: differs", "ctx_changed": "supporting context changed", "kept_assumption": "this amount stays your assumption", "json": "Result (JSON)", "tech": "Technical details", "back": "Back to the project",
            "legacy": "Start a draft from a legacy calendar and alternatives (explicit migration; the legacy records stay unchanged)", "migrate": "Make a migrated draft", "cal": "Calendar", "untested": "untested", "tested": "tested", "day_short": "day's shortfall",
            "which_unknown": "which payment is short depends on a priority that is not stated", "alloc_unc": "different eligible pools: the shortfall can depend on the order; tested orders only", "hyp_split": "hypothetical fixed split — not the instrument's contractual settlement method",
            "src_split": "fixed split stated by a source", "unexec": "not executed: cash not paid in full; principal stays outstanding", "not_decision": "Draft only. Nothing here reviews a fact, adopts a source, approves anything or recommends a transaction.", "fictional": "fictional practice plan",
            "num_rule": "Numbers: 1,234.5 (English rule).", "outstanding": "outstanding", "available": "available", "retired": "retired", "no_rank": "Not ranked: no best plan, no probability.", "diff": "Difference vs the first plan", "mismatch": "Not comparable — differs in", "fork": "Fork from a checkpoint",
            "transfers": "Transfers between accounts", "from": "From account", "fuses": "Its permitted uses", "to": "To account", "tentity": "To entity (blank = same)", "rrule": "Restrictions", "rbasis": "Release basis", "nuses": "New permitted uses (release only)", "rref": "Release reference", "rtext": "Release wording (as stated)",
            "ctx": "Source context (exact saved version)", "ctxdetach": "Detach the source context", "ctxsrc": "Amount is the cited value (source)", "srcamt": "Amount is the cited value of (association)", "srccash": "Cash principal is the cited value of", "srcshare": "Share principal is the cited value of", "total": "Stated total principal (mixed)", "srctotal": "Stated total is the cited value of", "occref": "Occurrence evidenced by (association)", "dateref": "Date evidenced by (association)", "evann": "Announced on", "evprc": "Priced on", "evcls": "Closed on", "evexr": "Exercised on", "evexp": "Right expires on", "on": "Interest on (instrument or facility)", "ibasis": "Interest basis", "ftiming": "Fee timing",
            "precedence": "Stated same-day order (one per line: LATER after EARLIER)", "migrate_opt": "Apply the current rules (semantics/2) to this new version — opt-in; earlier versions and their results stay as recorded",
            "sem_v1": "Saved under the R03-15 rules (semantics/1).", "ord_h": "Same-day order", "ord_excluded": "Named order not tested (contradicts a stated order)", "ord_res": "How each stated order was resolved", "ord_applied": "applied", "ord_not_applied": "not applied",
            "inter_h": "Other orders consistent with the stated edges", "inter_lead": "The named scenarios are not every possible order. These interleavings of receipts and transfers into the day's payments were also tested; a payment whose result changes is order-dependent.",
            "iscope_h": "Interest after a principal change", "iscope_lead": "Not an interest calculation: an interest amount after a principal change is used only when it is stated as fixed cash independent of the remaining principal.",
            "xfer_h": "Transfers", "moved": "moved", "ctx_h": "Source contexts of plan items", "assoc": "Association", "origins": "Field origins", "detached": "detached (unsupported assumption)",
            "cond_h": "Conditional example", "unres_lots": "Cash with unresolved balance", "disjoint": "Computed separately",
            "prec_exact": "Calculation: exact (yuclaw.calc-precision/exact-1, semantics/4). Amounts are calculated and recorded without rounding; a value with no exact decimal form is refused, never rounded.",
            "prec_legacy": "Calculation: legacy precision as recorded (semantics/1–3). Every result amount was written to 6 decimals of the plan unit (one dollar in USD millions, one-thousandth of a dollar in USD thousands); a short payment can show an unpaid amount of 0. The payment state itself was decided before rounding. This record is not relabelled exact.",
            "exact_opt": "Create this new version under the exact calculation contract (semantics/4) — opt-in; earlier versions, their results and packages stay as recorded",
            "trans_h": "Before / after: recorded precision vs exact calculation", "trans_none": "No result amount or state differs between the recorded precision and the exact calculation for this plan.",
            "trans_item": "Item", "trans_field": "Field", "trans_old": "Recorded semantics", "trans_new": "Exact", "trans_states": "A payment state changes under the exact calculation."},
     "fr": {"h": "Plans de financement", "lead": "Un plan daté avec plusieurs opérations de financement : quels paiements listés il peut couvrir, ce qui reste impayé, la capacité de facilité et le principal restants, et l'effet sur le nombre d'actions. Recherche provisoire uniquement : rien ici ne recommande d'emprunter, d'émettre ou de négocier.",
            "none": "Aucun plan de financement dans ce projet pour l'instant.", "plans": "Plans de ce projet", "new": "Nouveau plan", "blank": "Plan vierge", "template": "Partir d'un plan d'exercice fictif", "start": "Ouvrir l'éditeur", "edit": "Modifier ce plan", "versions": "Versions", "label": "Nom",
            "basics": "Paramètres du plan", "unit": "Unité monétaire (une seule devise)", "entity": "Entité de référence", "share_class": "Catégorie d'actions", "share_unit": "Unité d'actions", "opening_shares": "Actions avant le plan", "asof": "Trésorerie d'ouverture au", "horizon": "Fin de l'horizon",
            "sameday": "Ordre le même jour", "sameday_basis": "Fondement d'un ordre indiqué", "omitted": "Usages d'exploitation NON inclus (séparés par des virgules)", "next_none": "J'ai vérifié : aucune obligation listée après l'horizon", "expected": "Exécuter le scénario explicite de clôture prévue",
            "pools": "Trésorerie d'ouverture par poche", "obligations": "Obligations listées", "receipts": "Encaissements listés", "facilities": "Facilités", "instruments": "Instruments", "actions": "Opérations de financement", "options": "Options pour la recherche de redressement (non exécutées dans le plan)",
            "id": "Id", "key": "Poche", "amount": "Montant", "uses": "Usages permis (séparés par des virgules, ANY ou UNKNOWN)", "date": "Date", "use": "Usage", "currency": "Devise (vide = celle du plan)", "timing": "Calendrier", "kind": "Type", "capacity": "Disponibilité restante", "expiry": "Échéance de la facilité",
            "confirmed": "Disponibilité confirmée", "rule": "Règle de retirage (renouvelable)", "principal": "Principal", "cform": "Forme de la modalité de conversion", "cvalue": "Modalité de conversion", "policy": "Fractions d'actions", "partial": "Règlement partiel permis", "maturity": "Échéance", "features": "Autres clauses (séparées par des virgules)",
            "fee": "Frais (montant)", "feepct": "Frais (% du brut)", "ref": "Facilité ou instrument", "price": "Prix d'émission par action", "cash": "Principal réglé en espèces", "share": "Principal converti", "interest": "Intérêts en espèces", "basis": "Fondement du partage",
            "add_row": "Ajouter une ligne", "preview": "Aperçu", "save": "Enregistrer une nouvelle version", "cancel": "Annuler (rien n'est enregistré)", "back_edit": "Revenir à la modification", "prev_h": "Aperçu — rien n'est encore enregistré", "result": "Résultat",
            "claim": "Ce que montre ce plan", "not_shown": "Aucun énoncé de couverture n'est affiché, car :", "limits": "Limites qui restent visibles", "scope": "Portée", "scen": "Scénarios testés", "obl": "Obligations listées par scénario", "due": "dû", "paid": "payé", "unpaid": "impayé", "state": "issue",
            "cash_lot": "Trésorerie par usage permis à la fin", "arith": "Solde arithmétique des flux demandés (ni trésorerie en banque, ni couverture)", "end_cash": "Trésorerie effective à la fin", "unpaid_total": "Obligations listées impayées à la fin", "cap": "Capacité des facilités (datée, sur toute la période)", "prin": "Principal des instruments (registre daté)",
            "shares": "Actions", "issued": "actions nouvelles", "after": "actions après", "sameday_h": "Paiements dus le même jour sans priorité connue", "kept": "Non exécuté dans ce plan", "blocked": "Bloqué (non résolu)", "problems": "Le plan n'est pas valide ; rien n'a été exécuté", "fx": "Éléments en devise étrangère (ni convertis, ni exécutés)",
            "trace": "Trace du registre daté (premier scénario)", "compare": "Comparer des plans", "compare_lead": "Choisissez jusqu'à quatre plans. Les écarts ne s'affichent que si obligations, horizon, devise, entité et catégorie d'actions concordent. Aucun plan n'est classé.", "compare_btn": "Comparer",
            "recovery": "Plus petits ensembles d'options testés", "recovery_lead": "Recherche parmi les options listées dans ce plan (huit au plus, 256 ensembles au plus), les plus petits d'abord. Un ensemble qui atteint la cible peut être enregistré comme plan ordinaire.", "target": "Cible", "all_listed": "toutes les obligations listées", "search": "Rechercher",
            "set": "Ensemble", "meets": "atteint la cible", "does_not": "n'atteint pas la cible", "invalid": "incompatibles ensemble", "save_set": "Enregistrer cet ensemble comme nouveau plan", "brief": "Note imprimable", "save_brief": "Enregistrer cette note", "saved_briefs": "Notes enregistrées de cette version", "reproduced": "recalculée : identique", "differs": "recalculée : différente", "ctx_changed": "contexte à l'appui modifié", "kept_assumption": "ce montant reste votre hypothèse", "json": "Résultat (JSON)", "tech": "Détails techniques", "back": "Retour au projet",
            "legacy": "Partir d'un calendrier et d'options existants (migration explicite ; les anciens enregistrements restent inchangés)", "migrate": "Créer un brouillon migré", "cal": "Calendrier", "untested": "non testés", "tested": "testés", "day_short": "insuffisance du jour",
            "which_unknown": "le paiement à court dépend d'une priorité non indiquée", "alloc_unc": "poches admissibles différentes : l'insuffisance peut dépendre de l'ordre ; ordres testés seulement", "hyp_split": "partage fixe hypothétique — pas le mode de règlement contractuel de l'instrument",
            "src_split": "partage fixe indiqué par une source", "unexec": "non exécuté : espèces non payées en entier ; le principal reste en circulation", "not_decision": "Provisoire uniquement. Rien ici ne valide un fait, n'adopte une source, n'approuve quoi que ce soit ni ne recommande une opération.", "fictional": "plan d'exercice fictif",
            "num_rule": "Nombres : 1\u00a0234,5 (règle française ; le point n'est pas accepté).", "outstanding": "en circulation", "available": "disponible", "retired": "retiré", "no_rank": "Aucun classement : ni meilleur plan, ni probabilité.", "diff": "Écart par rapport au premier plan", "mismatch": "Non comparable — diffère par", "fork": "Bifurquer depuis un point de contrôle",
            "transfers": "Virements entre comptes", "from": "Compte d'origine", "fuses": "Ses usages permis", "to": "Compte de destination", "tentity": "Entité de destination (vide = la même)", "rrule": "Restrictions", "rbasis": "Fondement de la levée", "nuses": "Nouveaux usages permis (levée seulement)", "rref": "Référence de la levée", "rtext": "Libellé de la levée (tel qu'indiqué)",
            "ctx": "Contexte source (version enregistrée exacte)", "ctxdetach": "Détacher le contexte source", "ctxsrc": "Le montant est la valeur citée (source)", "srcamt": "Le montant est la valeur citée de (association)", "srccash": "Le principal en espèces est la valeur citée de", "srcshare": "Le principal en actions est la valeur citée de", "total": "Total du principal indiqué (mixte)", "srctotal": "Le total indiqué est la valeur citée de", "occref": "Réalisation établie par (association)", "dateref": "Date établie par (association)", "evann": "Annoncé le", "evprc": "Prix fixé le", "evcls": "Clôturé le", "evexr": "Exercé le", "evexp": "Le droit expire le", "on": "Intérêts sur (instrument ou facilité)", "ibasis": "Fondement des intérêts", "ftiming": "Moment des frais",
            "precedence": "Ordre indiqué le même jour (une ligne par ordre : ULTÉRIEUR après ANTÉRIEUR)", "migrate_opt": "Appliquer les règles actuelles (sémantique/2) à cette nouvelle version — sur option ; les versions antérieures et leurs résultats restent tels qu'enregistrés",
            "sem_v1": "Enregistré selon les règles R03-15 (sémantique/1).", "ord_h": "Ordre le même jour", "ord_excluded": "Ordre nommé non testé (contredit un ordre indiqué)", "ord_res": "Résolution de chaque ordre indiqué", "ord_applied": "appliqué", "ord_not_applied": "non appliqué",
            "inter_h": "Autres ordres compatibles avec les ordres indiqués", "inter_lead": "Les scénarios nommés ne sont pas tous les ordres possibles. Ces intercalations des encaissements et virements parmi les paiements du jour ont aussi été testées ; un paiement dont le résultat change dépend de l'ordre.",
            "iscope_h": "Intérêts après une variation du principal", "iscope_lead": "Pas un calcul d'intérêts : un montant d'intérêts après une variation du principal n'est utilisé que s'il est indiqué comme montant fixe en espèces indépendant du principal restant.",
            "xfer_h": "Virements", "moved": "transféré", "ctx_h": "Contextes source des éléments du plan", "assoc": "Association", "origins": "Origine des champs", "detached": "détaché (hypothèse non étayée)",
            "cond_h": "Exemple conditionnel",
            "prec_exact": "Calcul : exact (yuclaw.calc-precision/exact-1, sémantique/4). Les montants sont calculés et enregistrés sans arrondi ; une valeur sans forme décimale exacte est refusée, jamais arrondie.",
            "prec_legacy": "Calcul : précision historique telle qu’enregistrée (sémantique/1 à 3). Chaque montant de résultat a été écrit à 6 décimales de l’unité du plan (un dollar en millions de USD, un millième de dollar en milliers de USD) ; un paiement insuffisant peut afficher un impayé de 0. L’état du paiement a été décidé avant l’arrondi. Cet enregistrement n’est pas présenté comme exact.",
            "exact_opt": "Créer cette nouvelle version selon le contrat de calcul exact (sémantique/4) — sur option ; les versions antérieures, leurs résultats et leurs paquets restent tels qu’enregistrés",
            "trans_h": "Avant / après : précision enregistrée et calcul exact", "trans_none": "Aucun montant ni état de résultat ne diffère entre la précision enregistrée et le calcul exact pour ce plan.",
            "trans_item": "Élément", "trans_field": "Champ", "trans_old": "Sémantique enregistrée", "trans_new": "Exact", "trans_states": "Un état de paiement change avec le calcul exact.", "unres_lots": "Trésorerie au solde non résolu", "disjoint": "Calculé séparément"}}
WORDS = {"en": {"UNRESOLVED_PRINCIPAL_CHANGED": "amount unresolved: the principal changed before this date", "UNRESOLVED_SAME_DAY_PRINCIPAL_CHANGE": "amount unresolved: the principal changes on the same date", "MODEL_INPUT_CONFLICT_AFTER_FULL_RETIREMENT": "model-input conflict: interest stated after a full retirement (neither paid nor dropped)",
                "UNRESOLVED_FUNDING_DEPENDS_ON_UNKNOWN_AMOUNT": "amount known; funding unresolved (shares cash with an unresolved outflow)", "FIXED_STATED_CASH": "fixed stated cash", "FIXED_STATED_CASH_AFTER_FULL_RETIREMENT": "fixed stated cash (after a full retirement)", "PRINCIPAL_DEPENDENT_NOT_MODELLED": "depends on the principal (not modelled)", "UNAFFECTED": "no principal change before it",
                "WITHHELD": "withheld (net receipt)", "POST_DISBURSEMENT": "paid after the disbursement", "PRE_DISBURSEMENT": "paid before the disbursement", "RETAIN": "kept (label change only)", "RELEASE": "released", "SOURCE": "source", "HYPOTHETICAL": "hypothetical (not a source fact)", "ASSUMPTION": "assumption",
                "FPLAN_ORDER_CONTRADICTION": "the selected order contradicts a stated order", "ORDERING_UNRESOLVED": "no named order is compatible with the stated edges", "CONDITIONAL_EXAMPLE_NOT_A_COMPLETE_STATEMENT": "conditional example: assumed amounts, not a complete statement", "INTEREST_SCOPE_UNRESOLVED": "an interest amount is unresolved after a principal change",
                "MODEL_INPUT_CONFLICT": "interest stated after a full retirement", "FUNDING_UNRESOLVED_AFTER_UNKNOWN_OUTFLOW": "later funding depends on an unresolved outflow", "TRANSFER_NOT_COMPUTED_RELEASE_AUTHORITY_UNKNOWN": "a release with unknown authority is not computed", "TRANSFER_NOT_COMPUTED_ENTITY_COMPATIBILITY_UNKNOWN": "a transfer to an unknown entity is not computed",
                "UNTESTED_SAME_DAY_ORDERS": "some same-day orders were not tested", "LISTED_OBLIGATIONS_COVERED_UNDER_UNSUPPORTED_ASSUMPTIONS": "covered only under unsupported assumptions", "RELEASE_AUTHORITY_UNKNOWN": "release authority unknown (not computed)", "ENTITY_COMPATIBILITY_UNKNOWN": "entity compatibility unknown (not computed)",
                "SUPPORTED": "supported", "CONFLICT": "conflict", "STALE": "stale", "MISSING": "missing", "NO_DOCUMENT": "no document", "BEFORE_PAYMENTS": "transfers before payments", "AFTER_PAYMENTS": "transfers after payments", "APPLIED": "applied", "NOT_APPLIED": "not applied",
                "SOURCE_CONTEXT_MISSING": "a cited source context is missing", "SOURCE_CONTEXT_DOCUMENT_CHANGED": "the cited document's bytes no longer match the pinned hash (earlier results are historical)", "SOURCE_CONTEXT_DOCUMENT_MISSING": "the cited document is no longer in the archive (earlier results are historical)", "SOURCE_CONTEXT_DOCUMENT_UNREADABLE": "the cited document cannot be read (earlier results are historical)", "SOURCE_CONTEXT_NOT_CHECKED_LIMIT": "not rechecked: request limit reached (not a conflict, not support)", "SOURCE_CONTEXT_NO_DOCUMENT": "the cited document has no archive record", "SOURCE_CHANGED": "document changed", "SOURCE_MISSING": "document missing", "SOURCE_UNREADABLE": "document unreadable", "NOT_CHECKED_LIMIT": "not checked (limit)", "DEPENDS_ON_PAYMENT_PRIORITY": "depends on payment priority", "SAME_IN_EVERY_PAYMENT_ORDER": "same in every payment order", "PAID": "paid", "SHORT_WHEN_DUE": "short when due (stays unpaid; a later receipt does not cure it)", "ORDER_DEPENDENT": "depends on the same-day order", "DAY_SHORTFALL_PRIORITY_UNKNOWN": "the day's total is short; which payment depends on an unknown priority",
                "NOT_DETERMINED_ELIGIBILITY_UNKNOWN": "not determined: cash with unknown permitted uses was held", "COMPUTED": "computed", "BLOCKED": "blocked by an unresolved item", "INVALID": "invalid", "LISTED_OBLIGATIONS_COVERED": "listed obligations covered", "NOT_SHOWN": "not shown",
                "RECEIPTS_FIRST": "receipts first", "PAYMENTS_FIRST": "payments first", "NARROWEST_FIRST": "most restricted cash first", "WIDEST_FIRST": "least restricted cash first", "UNKNOWN": "unknown (both tested)", "CONFIRMED": "confirmed", "ASSUMED": "assumed", "EXPECTED_ON_OR_ABOUT": "expected on or about (unconfirmed)",
                "NON_REVOLVING": "non-revolving", "REVOLVING": "revolving (explicit rule)", "DRAW": "Debt draw", "EQUITY": "Equity receipt", "REPAY": "Repayment", "REDEEM": "Cash redemption", "CONVERT": "Conversion", "MIXED": "Fixed cash/share split", "TRANSFER": "Transfer",
                "PRICE": "price per share", "PER_1000": "shares per 1,000 of principal", "FLOOR_NO_CASH": "round down, no cash", "FLOOR_CASH_IN_LIEU": "round down, cash in lieu", "HYPOTHETICAL_FIXED_SPLIT": "hypothetical fixed split", "SOURCE_STATED_FIXED_SPLIT": "source-stated fixed split",
                "EXECUTED": "executed", "UNEXECUTED_CASH_NOT_PAID": "not executed (cash not paid in full)", "PARTLY_EXECUTED_PRO_RATA": "partly executed under the stated pro-rata rule", "BLOCKED_POLICY": "blocked: a policy is missing", "BLOCKED_UNSUPPORTED": "blocked: unsupported contract feature", "NOT_RUN": "not run", "OK": "ok",
                "AFTER_HORIZON": "after the horizon", "EXPECTED_CLOSE_NOT_CONFIRMED": "expected close not confirmed", "TIMING_UNKNOWN": "date unknown", "OBLIGATION_DATE_UNKNOWN": "date unknown", "RESTRICTIONS_RETAINED_LABEL_ONLY": "label change only; restrictions kept", "INSTRUMENT_RETIRED_BEFORE_DATE": "instrument retired before this date",
                "CAPACITY_EXCEEDED": "a draw exceeds the remaining availability", "FACILITY_EXPIRED": "the facility has expired", "AVAILABILITY_RULE_UNKNOWN": "the availability rule is unknown", "AVAILABILITY_UNCONFIRMED": "availability is not confirmed", "CAPACITY_NOT_STATED": "remaining availability is not stated", "OVER_REPAYMENT": "repayment exceeds outstanding principal",
                "OVER_RETIREMENT": "retirement exceeds outstanding principal", "PARTIAL_SETTLEMENT_POLICY_MISSING": "partial settlement is not stated as permitted", "SHARE_POLICY_MISSING": "fractional-share policy missing", "CASH_IN_LIEU_TERMS_MISSING": "cash-in-lieu terms missing", "UNSUPPORTED_CONTRACT_FEATURE": "unsupported contract feature", "CONVERSION_TERM_MISSING": "conversion term missing",
                "FOREIGN_CURRENCY_ITEM_NOT_CONVERTED": "an item is in another currency (nothing is converted)", "UNRESOLVED_SETTLEMENT_POLICY_OR_FEATURE": "a settlement policy or contract feature is unresolved", "UNRESOLVED_SHARE_COUNT": "a share count is unresolved", "OPENING_DATE_UNKNOWN": "the opening cash date is unknown",
                "RECEIPT_ELIGIBILITY_UNKNOWN": "a receipt's permitted uses are unknown", "SOURCE_CONTEXT_STALE": "a cited source context changed since it was recorded (stale)", "SOURCE_CONTEXT_CONFLICT": "a cited source context conflicts with the request", "AMOUNT_SOURCE_VALUE_MISMATCH": "an amount marked as the cited value is not that value, so the source does not support it", "AMOUNT_SOURCE_UNIT_MISMATCH": "an amount marked as the cited value is in another unit or scale than the plan; nothing is converted", "AMOUNT_SOURCE_REFERENCE_MISMATCH": "an amount marked as the cited value points to another association version than the one it is bound to", "AMOUNT_SOURCE_UNRESOLVED": "an amount marked as the cited value cannot be checked (its association or cited value is missing or unreadable)", "SOURCE_CONTEXT_NOT_CHECKED": "a cited source context is not fully checked", "LISTED_OBLIGATIONS_NOT_ALL_PAID": "not every listed obligation is paid in every tested scenario", "MEETS": "meets the target", "DOES_NOT_MEET": "does not meet the target", "ISSUED": "issued", "UNRESOLVED": "unresolved", "NOT_CHECKED": "not checked", "NONE_LISTED": "none listed (checked)"},
         "fr": {"UNRESOLVED_PRINCIPAL_CHANGED": "montant non résolu : le principal a varié avant cette date", "UNRESOLVED_SAME_DAY_PRINCIPAL_CHANGE": "montant non résolu : le principal varie à la même date", "MODEL_INPUT_CONFLICT_AFTER_FULL_RETIREMENT": "conflit de saisie : intérêts indiqués après un retrait complet (ni payés ni supprimés)",
                "UNRESOLVED_FUNDING_DEPENDS_ON_UNKNOWN_AMOUNT": "montant connu ; financement non résolu (trésorerie partagée avec une sortie non résolue)", "FIXED_STATED_CASH": "montant fixe indiqué en espèces", "FIXED_STATED_CASH_AFTER_FULL_RETIREMENT": "montant fixe indiqué (après un retrait complet)", "PRINCIPAL_DEPENDENT_NOT_MODELLED": "dépend du principal (non modélisé)", "UNAFFECTED": "aucune variation du principal avant",
                "WITHHELD": "retenus (encaissement net)", "POST_DISBURSEMENT": "payés après le versement", "PRE_DISBURSEMENT": "payés avant le versement", "RETAIN": "conservées (changement de libellé seulement)", "RELEASE": "levées", "SOURCE": "source", "HYPOTHETICAL": "hypothétique (pas un fait source)", "ASSUMPTION": "hypothèse",
                "FPLAN_ORDER_CONTRADICTION": "l'ordre choisi contredit un ordre indiqué", "ORDERING_UNRESOLVED": "aucun ordre nommé n'est compatible avec les ordres indiqués", "CONDITIONAL_EXAMPLE_NOT_A_COMPLETE_STATEMENT": "exemple conditionnel : montants supposés, pas un énoncé complet", "INTEREST_SCOPE_UNRESOLVED": "un montant d'intérêts n'est pas résolu après une variation du principal",
                "MODEL_INPUT_CONFLICT": "intérêts indiqués après un retrait complet", "FUNDING_UNRESOLVED_AFTER_UNKNOWN_OUTFLOW": "le financement ultérieur dépend d'une sortie non résolue", "TRANSFER_NOT_COMPUTED_RELEASE_AUTHORITY_UNKNOWN": "une levée au fondement inconnu n'est pas calculée", "TRANSFER_NOT_COMPUTED_ENTITY_COMPATIBILITY_UNKNOWN": "un virement vers une entité inconnue n'est pas calculé",
                "UNTESTED_SAME_DAY_ORDERS": "certains ordres le même jour n'ont pas été testés", "LISTED_OBLIGATIONS_COVERED_UNDER_UNSUPPORTED_ASSUMPTIONS": "couvertes seulement sous des hypothèses non étayées", "RELEASE_AUTHORITY_UNKNOWN": "fondement de la levée inconnu (non calculé)", "ENTITY_COMPATIBILITY_UNKNOWN": "compatibilité d'entité inconnue (non calculée)",
                "SUPPORTED": "étayé", "CONFLICT": "conflit", "STALE": "périmé", "MISSING": "manquant", "NO_DOCUMENT": "aucun document", "BEFORE_PAYMENTS": "virements avant les paiements", "AFTER_PAYMENTS": "virements après les paiements", "APPLIED": "appliqué", "NOT_APPLIED": "non appliqué",
                "SOURCE_CONTEXT_MISSING": "un contexte source cité est manquant", "SOURCE_CONTEXT_DOCUMENT_CHANGED": "les octets du document cité ne correspondent plus à l'empreinte épinglée (les résultats antérieurs sont historiques)", "SOURCE_CONTEXT_DOCUMENT_MISSING": "le document cité n'est plus dans l'archive (les résultats antérieurs sont historiques)", "SOURCE_CONTEXT_DOCUMENT_UNREADABLE": "le document cité est illisible (les résultats antérieurs sont historiques)", "SOURCE_CONTEXT_NOT_CHECKED_LIMIT": "non revérifié : limite de la requête atteinte (ni conflit ni appui)", "SOURCE_CONTEXT_NO_DOCUMENT": "le document cité n'a aucun enregistrement d'archive", "SOURCE_CHANGED": "document modifié", "SOURCE_MISSING": "document manquant", "SOURCE_UNREADABLE": "document illisible", "NOT_CHECKED_LIMIT": "non vérifié (limite)", "DEPENDS_ON_PAYMENT_PRIORITY": "dépend de la priorité des paiements", "SAME_IN_EVERY_PAYMENT_ORDER": "identique dans tout ordre de paiement", "PAID": "payé", "SHORT_WHEN_DUE": "à court à l'échéance (reste impayé ; un encaissement ultérieur ne le régularise pas)", "ORDER_DEPENDENT": "dépend de l'ordre le même jour", "DAY_SHORTFALL_PRIORITY_UNKNOWN": "le total du jour est à court ; le paiement concerné dépend d'une priorité inconnue",
                "NOT_DETERMINED_ELIGIBILITY_UNKNOWN": "non déterminé : de la trésorerie aux usages inconnus était détenue", "COMPUTED": "calculé", "BLOCKED": "bloqué par un élément non résolu", "INVALID": "non valide", "LISTED_OBLIGATIONS_COVERED": "obligations listées couvertes", "NOT_SHOWN": "non affiché",
                "RECEIPTS_FIRST": "encaissements d'abord", "PAYMENTS_FIRST": "paiements d'abord", "NARROWEST_FIRST": "trésorerie la plus restreinte d'abord", "WIDEST_FIRST": "trésorerie la moins restreinte d'abord", "UNKNOWN": "inconnu (les deux testés)", "CONFIRMED": "confirmé", "ASSUMED": "supposé", "EXPECTED_ON_OR_ABOUT": "prévu vers cette date (non confirmé)",
                "NON_REVOLVING": "non renouvelable", "REVOLVING": "renouvelable (règle explicite)", "DRAW": "Tirage de dette", "EQUITY": "Encaissement d'actions", "REPAY": "Remboursement", "REDEEM": "Rachat en espèces", "CONVERT": "Conversion", "MIXED": "Partage fixe espèces/actions", "TRANSFER": "Virement",
                "PRICE": "prix par action", "PER_1000": "actions par 1\u00a0000 de principal", "FLOOR_NO_CASH": "arrondi inférieur, sans espèces", "FLOOR_CASH_IN_LIEU": "arrondi inférieur, espèces en remplacement", "HYPOTHETICAL_FIXED_SPLIT": "partage fixe hypothétique", "SOURCE_STATED_FIXED_SPLIT": "partage fixe indiqué par une source",
                "EXECUTED": "exécuté", "UNEXECUTED_CASH_NOT_PAID": "non exécuté (espèces non payées en entier)", "PARTLY_EXECUTED_PRO_RATA": "partiellement exécuté selon la règle au prorata indiquée", "BLOCKED_POLICY": "bloqué : une règle manque", "BLOCKED_UNSUPPORTED": "bloqué : clause non prise en charge", "NOT_RUN": "non exécuté", "OK": "ok",
                "AFTER_HORIZON": "après l'horizon", "EXPECTED_CLOSE_NOT_CONFIRMED": "clôture prévue non confirmée", "TIMING_UNKNOWN": "date inconnue", "OBLIGATION_DATE_UNKNOWN": "date inconnue", "RESTRICTIONS_RETAINED_LABEL_ONLY": "changement de libellé seulement ; restrictions conservées", "INSTRUMENT_RETIRED_BEFORE_DATE": "instrument retiré avant cette date",
                "CAPACITY_EXCEEDED": "un tirage dépasse la disponibilité restante", "FACILITY_EXPIRED": "la facilité est échue", "AVAILABILITY_RULE_UNKNOWN": "la règle de disponibilité est inconnue", "AVAILABILITY_UNCONFIRMED": "la disponibilité n'est pas confirmée", "CAPACITY_NOT_STATED": "la disponibilité restante n'est pas indiquée", "OVER_REPAYMENT": "le remboursement dépasse le principal en circulation",
                "OVER_RETIREMENT": "le retrait dépasse le principal en circulation", "PARTIAL_SETTLEMENT_POLICY_MISSING": "le règlement partiel n'est pas indiqué comme permis", "SHARE_POLICY_MISSING": "règle des fractions d'actions manquante", "CASH_IN_LIEU_TERMS_MISSING": "modalités des espèces en remplacement manquantes", "UNSUPPORTED_CONTRACT_FEATURE": "clause contractuelle non prise en charge", "CONVERSION_TERM_MISSING": "modalité de conversion manquante",
                "FOREIGN_CURRENCY_ITEM_NOT_CONVERTED": "un élément est dans une autre devise (rien n'est converti)", "UNRESOLVED_SETTLEMENT_POLICY_OR_FEATURE": "une règle de règlement ou une clause n'est pas résolue", "UNRESOLVED_SHARE_COUNT": "un nombre d'actions n'est pas résolu", "OPENING_DATE_UNKNOWN": "la date de la trésorerie d'ouverture est inconnue",
                "RECEIPT_ELIGIBILITY_UNKNOWN": "les usages permis d'un encaissement sont inconnus", "SOURCE_CONTEXT_STALE": "un contexte source cité a changé depuis son enregistrement (périmé)", "SOURCE_CONTEXT_CONFLICT": "un contexte source cité contredit la demande", "AMOUNT_SOURCE_VALUE_MISMATCH": "un montant indiqué comme valeur citée n'est pas cette valeur ; la source ne l'étaye donc pas", "AMOUNT_SOURCE_UNIT_MISMATCH": "un montant indiqué comme valeur citée est dans une autre unité ou échelle que le plan ; rien n'est converti", "AMOUNT_SOURCE_REFERENCE_MISMATCH": "un montant indiqué comme valeur citée renvoie à une autre version d'association que celle à laquelle il est lié", "AMOUNT_SOURCE_UNRESOLVED": "un montant indiqué comme valeur citée ne peut pas être vérifié (association ou valeur citée manquante ou illisible)", "SOURCE_CONTEXT_NOT_CHECKED": "un contexte source cité n'est pas entièrement vérifié", "LISTED_OBLIGATIONS_NOT_ALL_PAID": "toutes les obligations listées ne sont pas payées dans chaque scénario testé", "MEETS": "atteint la cible", "DOES_NOT_MEET": "n'atteint pas la cible", "ISSUED": "émises", "UNRESOLVED": "non résolu", "NOT_CHECKED": "non vérifié", "NONE_LISTED": "aucune listée (vérifié)"}}
REFUSALS_FR = {"FPLAN_INPUT": "Saisie du plan non valide. Rien n'a été enregistré.", "FPLAN_NUMBER": "Nombre non valide selon la règle française (1\u00a0234,5 ; le point n'est pas accepté). Rien n'a été enregistré.", "FPLAN_UNIT": "Unité non prise en charge. Rien n'a été enregistré.",
               "FPLAN_STALE_PREVIEW": "Cet aperçu ne correspond plus au plan ou à sa cible. Rien n'a été enregistré ; prévisualisez à nouveau.", "FPLAN_STALE_TARGET": "Ce plan a une version plus récente que celle prévisualisée. Rien n'a été enregistré.",
               "FPLAN_ORDER_CYCLE": "L'ordre indiqué le même jour forme un cycle. Rien n'a été exécuté.", "FPLAN_LIMIT": "Une limite est dépassée. Rien n'a été exécuté.", "FPLAN_WITNESS": "Cet ensemble n'a pas été testé comme atteignant la cible. Rien n'a été enregistré.", "FPLAN_AUTHORITY_REFUSED": "Un plan ne peut porter aucun champ d'autorité. Rien n'a été enregistré.", "FPLAN_ENTITY": "Indiquez l'entité de référence du plan (l'entité juridique dont les paiements sont listés). Rien n'a été exécuté ni enregistré.",
               "FPLAN_ORDER_CONTRADICTION": "L'ordre choisi le même jour contredit un ordre indiqué entre deux opérations. Rien n'a été calculé ni enregistré.", "FPLAN_ORDER_UNKNOWN_REF": "Un ordre indiqué nomme un élément qui n'existe pas dans ce plan. Rien n'a été exécuté.",
               "FPLAN_ORDER_SELF_EDGE": "Un élément ne peut pas suivre lui-même. Rien n'a été exécuté.", "FPLAN_ORDER_CROSS_DATE": "Un ordre le même jour ne peut relier deux dates différentes. Rien n'a été exécuté.", "FPLAN_ORDER_AMBIGUOUS_REF": "Un ordre indiqué nomme une conversion sans mouvement de trésorerie ; nommez sa composante. Rien n'a été exécuté.",
               "FPLAN_TRANSFER_CURRENCY": "Un virement dans une autre devise est refusé (aucune conversion). Rien n'a été exécuté.", "FPLAN_SEMANTICS": "Version sémantique non prise en charge. Rien n'a été exécuté.", "LEDGER_ORDER_VERIFY": "L'ordre effectif ne respecte pas un ordre indiqué. Rien n'a été affiché."}
ROWS = {"pl": ("key", "amount", "uses", "entity", "currency", "ctx", "ctxdetach"), "ob": ("id", "date", "amount", "use", "entity", "currency", "on", "ibasis", "ctx", "ctxsrc", "ctxdetach"), "rc": ("id", "date", "amount", "uses", "timing", "currency", "ctx", "ctxsrc", "ctxdetach"), "fa": ("id", "kind", "capacity", "expiry", "confirmed", "rule"),
        "in": ("id", "principal", "cform", "cvalue", "policy", "partial", "maturity", "features"), "ac": ("id", "kind", "date", "amount", "fee", "feepct", "ftiming", "ref", "timing", "uses", "price", "cash", "share", "interest", "ibasis", "basis", "total", "srcamt", "srccash", "srcshare", "srctotal", "occref", "dateref", "evann", "evprc", "evcls", "evexr", "evexp", "ctx", "ctxdetach"),
        "tr": ("id", "date", "amount", "from", "fuses", "to", "tentity", "currency", "rrule", "rbasis", "nuses", "rref", "rtext", "ctx", "ctxsrc", "ctxdetach"),
        "op": ("id", "kind", "date", "amount", "fee", "feepct", "ref", "timing", "uses", "price", "cash", "share", "interest", "basis")}
SEC = {"pl": "pools", "ob": "obligations", "rc": "receipts", "fa": "facilities", "in": "instruments", "ac": "actions", "tr": "transfers", "op": "options"}
NUMERIC = {"amount", "capacity", "principal", "cvalue", "fee", "feepct", "price", "cash", "share", "interest", "total"}
ASSOC_SELECTS = ("ctx", "srcamt", "srccash", "srcshare", "srctotal", "occref", "dateref")     # R03-22 W01: association-version selects (exact id@rev)
PRIMARY_TARGET = {"DRAW": "gross", "EQUITY": "gross", "REPAY": "amount", "REDEEM": "principal", "CONVERT": "principal"}
SELECTS = {"kind_fa": F.FACILITY_KINDS, "kind_ac": ("DRAW", "EQUITY", "REPAY", "REDEEM", "CONVERT", "MIXED"), "timing": ("CONFIRMED", "ASSUMED", "EXPECTED_ON_OR_ABOUT", "UNKNOWN"), "confirmed": ("yes", "no"), "cform": ("PRICE", "PER_1000"),
           "policy": ("", "FLOOR_NO_CASH", "FLOOR_CASH_IN_LIEU"), "partial": ("no", "yes"), "basis": ("HYPOTHETICAL_FIXED_SPLIT", "SOURCE_STATED_FIXED_SPLIT"),
           "ibasis": ("",) + F.INTEREST_BASES, "ftiming": F.FEE_TIMINGS, "rrule": ("RETAIN", "RELEASE"), "rbasis": ("", "SOURCE", "HYPOTHETICAL", "UNKNOWN")}
TEMPLATES = ("K01", "K02:staged", "K02:equity_late", "K03", "K04", "K05", "K06", "K06:two", "K07", "K07:sequence", "K07:unfunded", "K08:price_floor", "K09")


def t(k, lang):
    return T["fr" if lang == "fr" else "en"][k]


def wd(k, lang):
    return WORDS["fr" if lang == "fr" else "en"].get(str(k), str(k))


WORDS["en"].setdefault("STATED", "your saved allocation rule"); WORDS["fr"].setdefault("STATED", "votre règle d’affectation enregistrée")   # R03-49 wf
WORDS["en"].setdefault("SAMEDAY_READING_DECIDES", "the same-day reading decides it (today's labels and the scenario-by-scenario reading differ)")
WORDS["fr"].setdefault("SAMEDAY_READING_DECIDES", "la lecture le même jour décide (les étiquettes actuelles et la lecture scénario par scénario diffèrent)")
WORDS["en"].setdefault("FX_SETTLEMENT_POLICY_DECIDES", "the settlement rounding stated on this plan decides it (the exact converted amount and the settled amount give different answers)")   # R03-51 xf (XF-FX-SETTLE-WORDS-01)
WORDS["fr"].setdefault("FX_SETTLEMENT_POLICY_DECIDES", "l’arrondi de règlement indiqué dans ce plan décide (le montant converti exact et le montant réglé donnent des réponses différentes)")
WORDS["fr"].setdefault("yes", "oui"); WORDS["fr"].setdefault("no", "non")          # R03-44 yj (YJ-FUNDING-01): the yes/no options were English on the French page
# R03-49 wj (R0349-WJ-CTXSTATE-01): the typed state of an item's source context (citectx.STATES) in words on the plan page ("PARTLY_CHECKED" was shown)
for _k, _en, _fr in (("SUPPORTED", "supported by the document", "étayé par le document"), ("CONFLICT", "in conflict with the document", "en conflit avec le document"),
                     ("PARTLY_CHECKED", "only partly checked", "vérifié en partie seulement"), ("STALE", "stale (a newer version exists)", "périmé (une version plus récente existe)"),
                     ("NO_DOCUMENT", "without a document", "sans document"), ("AMBIGUOUS_PASSAGE", "ambiguous (more than one passage)", "ambigu (plus d’un passage)"),
                     ("NO_CELL", "not found in the document", "introuvable dans le document"), ("SOURCE_CHANGED", "the document changed since it was checked", "le document a changé depuis la vérification"),
                     ("SOURCE_MISSING", "the document is missing", "le document est manquant"), ("SOURCE_UNREADABLE", "the document is unreadable", "le document est illisible"),
                     ("NOT_CHECKED_LIMIT", "not checked (size limit)", "non vérifié (limite de taille)")):
    WORDS["en"].setdefault(_k, _en); WORDS["fr"].setdefault(_k, _fr)


CITED_FR = [   # R03-21 W02: the cited-value checks explain themselves in French too (EN detail -> FR sentence); other refusals keep their text
    (r"^(?P<i>.+?): the amount (?P<a>\S+) is not the cited value (?P<v>\S+); .*$", "{i} : le montant {a} n'est pas la valeur citée {v} ; saisissez la valeur citée ou décochez « le montant est la valeur citée ». Rien n'a été enregistré."),
    (r"^(?P<i>.+?): the cited value \((?P<v>.*?), unit (?P<u>.*?)\) is not in the plan's money unit (?P<pu>.*?); nothing is converted$", "{i} : la valeur citée ({v}, unité {u}) n'est pas dans l'unité monétaire du plan {pu} ; rien n'est converti. Rien n'a été enregistré."),
    (r"^(?P<i>.+?): the cited value is (?P<n>.*?)'s \((?P<t>.*?)\); this item belongs to (?P<e>.*?); nothing is carried across issuers$", "{i} : la valeur citée est celle de {n} ({t}) ; cet élément appartient à {e} ; rien n'est reporté d'un émetteur à l'autre. Rien n'a été enregistré."),
    (r"^(?P<i>.+?): the issuer of the cited value could not be established from its question; .*$", "{i} : l'émetteur de la valeur citée n'a pas pu être établi à partir de sa question ; elle ne peut pas être marquée comme valeur citée. Rien n'a été enregistré."),
    (r"^(?P<i>.+?): the cited value must come from the association version the item is bound to$", "{i} : la valeur citée doit venir de la version d'association liée à l'élément. Rien n'a été enregistré."),
    (r"^(?P<i>.+?): the cited association (?P<c>.*) is missing$", "{i} : l'association citée {c} est introuvable. Rien n'a été enregistré."),
    (r"^(?P<i>.+?): (?P<t>\w+) is not the cited value (?P<v>\S+) of (?P<c>\S+) \(it is (?P<a>\S+)\); .*$", "{i} : {t} n'est pas la valeur citée {v} de {c} (il vaut {a}) ; saisissez la valeur citée ou retirez l'association. Rien n'a été enregistré."),
    (r"^(?P<i>.+?): a mixed settlement's amounts are sourced per part.*$", "{i} : les montants d'un règlement mixte sont sourcés par partie (espèces, actions, total) ; choisissez l'association de chaque partie. Rien n'a été enregistré."),
    (r"^(?P<i>.+?): (?P<f>\w+) is sourced only on a mixed settlement$", "{i} : {f} n'est sourcé que pour un règlement mixte. Rien n'a été enregistré."),
    (r"^(?P<i>.+?): the evidence association (?P<c>.*) is missing$", "{i} : l'association de preuve {c} est introuvable. Rien n'a été enregistré."),
    (r"^CHRONOLOGY_CASH_DATE_CONFLICT: (?P<i>.+?): the action is dated (?P<d>\S+) but its (?:closing|exercise) is (?P<s>\S+); .*$", "{i} : l'opération est datée du {d} mais son règlement (clôture ou exercice) est le {s} ; la date de trésorerie est la date de règlement. Rien n'a été enregistré."),
    (r"^CHRONOLOGY_ORDER: (?P<i>.+?): (?P<r>.*)$", "{i} : ordre chronologique impossible ({r}). Rien n'a été enregistré."),
    (r"^(?P<i>.+?): a financing action's amount is not marked as the cited value through its source context.*$", "{i} : le montant d'une opération de financement n'est pas marqué comme valeur citée par son contexte source (sa référence désigne une facilité, un instrument ou une répartition) ; utilisez « Le montant est la valeur citée de (association) » sur l'opération, ou gardez le contexte comme simple appui. Rien n'a été enregistré.")]


def refusal(exc, lang):
    code = getattr(exc, "code", None)
    if lang == "fr" and code == "FPLAN_INPUT":
        import re as _re
        detail = str(exc).split(": ", 1)[-1]
        for pat, fr in CITED_FR:
            m = _re.match(pat, detail)
            if m:
                return fr.format(**m.groupdict())
    if lang == "fr" and code == "FPLAN_STALE_TARGET":                              # R03-44 yi (R0343-XE-FR-01): the revisions and the next action, as in English
        import re as _re
        m = _re.match(r"^(?P<i>\S+) has a newer revision \((?P<n>\d+)\) than the one previewed \((?P<m>\d+)\)", str(exc).split(": ", 1)[-1])
        if m:
            return (f"Le plan {m['i']} a une version plus récente (révision {m['n']}) que celle prévisualisée (révision {m['m']}). Rien n\u2019a été enregistré. "
                    + K.next_action(code, "fr", exc=exc)).strip()
    if lang == "fr" and code in REFUSALS_FR:
        return REFUSALS_FR[code] + (" (" + _number_detail_fr(str(exc).split(": ", 1)[-1]) + ")" if code == "FPLAN_NUMBER" else "")
    return V.refusal(exc, lang)


def _number_detail_fr(detail):
    """R03-52 xj (R0352-XJ-FRFUND-01): the FPLAN_NUMBER detail "<field>: '<typed>'" (a Python repr) in French: 'Montant : « abc »' with
    U+00A0; the typed text keeps its bytes. A detail of another shape is returned unchanged."""
    import ast as _ast
    import re as _re
    m = _re.fullmatch(r"(?s)(?P<w>[^:]+): (?P<v>'.*'|\".*\")", detail)
    if not m:
        return detail
    try:
        v = _ast.literal_eval(m["v"])
    except (ValueError, SyntaxError):
        return detail
    return f"{m['w']}{_frtypo.colon('fr')} «\u00a0{v}\u00a0»" if isinstance(v, str) else detail


def num(v, lang):
    return V.num(v, lang) if v not in (None, "") else "—"


def q1(q, k, d=""):
    return V.q1(q, k, d)


def shell(lang, title, body, q, flash=None, printable=False):
    return K.shell(lang, title, "projects", f'<p class="banner">{e(t("not_decision", lang))}</p>' + body, q, flash=flash, printable=printable)


def tech(lang, body):
    return f'<details><summary>{e(t("tech", lang))}</summary>{body}</details>'


def _ctx(desk, plan):
    """Current typed source-context states of plan items that cite an association (empty when none does)."""
    if not any(x.get("context_ref") for x in F._context_items(plan)):
        return []
    from v9.delta import citectx as CX
    return CX.plan_context_states(desk, plan)


MONEY_UNIT_OPTIONS = ("USD millions", "CAD millions", "EUR millions", "GBP millions", "USD", "CAD", "USD thousands", "CAD thousands", "EUR thousands", "GBP thousands", "EUR", "GBP")


_SCALE_FR = {"millions": "millions", "thousands": "milliers", "billions": "milliards"}


def unit_word(u, lang) -> str:
    """R03-44 yj (YJ-FUNDING-01): a unit's display words in the page language (the submitted value and the stored unit stay the English code)."""
    if lang != "fr" or not isinstance(u, str):
        return u
    import re as _re
    m = _re.fullmatch(r"([A-Z]{3}) (millions|thousands|billions)", u)
    if m:
        return f"{_SCALE_FR[m.group(2)]} de {m.group(1)}"
    return {"millions of shares": "millions d’actions", "thousands of shares": "milliers d’actions", "billions of shares": "milliards d’actions", "shares": "actions"}.get(u, u)


def _unit_opt(u, selected, lang) -> str:
    """One unit option: English markup unchanged; in French the option keeps the unit code as its value and shows the French words."""
    if lang != "fr":
        return f'<option{" selected" if selected else ""}>{K.esc(u)}</option>'
    return f'<option value="{K.esc_exact(u)}"{" selected" if selected else ""}>{K.esc(unit_word(u, lang))}</option>'


def unit_options(current: str | None) -> tuple:
    """R0325-UNIT-01: every money unit the plan engine accepts (fplan.money_unit), the earlier six first and unchanged; a plan's own unit
    is always one of the options, so an unchanged edit can never relabel it with the first option (e.g. USD thousands -> USD millions)."""
    cur = (current or "").strip()
    return MONEY_UNIT_OPTIONS if not cur or cur in MONEY_UNIT_OPTIONS else MONEY_UNIT_OPTIONS + (cur,)

def ctx_options(desk) -> list:
    """Every saved citation-context version in this (isolated) desk: (value 'id@rev', label). Selection is by exact version,
    never by ticker or name similarity."""
    st = R.ResearchStore(desk.root); out = []
    for rec in st.current("CITATION_CONTEXT"):
        for h in st.history(rec["id"]):
            b = h["body"]; out.append((f'{h["id"]}@{h["revision"]}', f'{h["id"]} v{h["revision"]} — {b["citation"]["fact_id"]} ({b["question"]["tid"]})'))
    return out


def bind_contexts(desk, plan) -> dict:
    """Records, on the plan items, the CURRENT typed state of each selected association version (`recorded_state`) and of each
    detached one (`state_at_detach`). Deterministic for a given store: the preview token binds it, so a context that changes
    between preview and save makes the preview stale."""
    from v9.delta import citectx as CX
    st = R.ResearchStore(desk.root)
    for x in F._context_items(plan):
        for fld, out in (("context_ref", "recorded_state"), ("context_detached", "state_at_detach")):
            cr = x.get(fld)
            if not cr:
                continue
            try:
                res = CX.check(desk, st.get(cr["id"], int(cr["rev"])))
                cur = res["state"]
                if st.history(cr["id"])[-1]["revision"] != int(cr["rev"]):
                    cur = "STALE"
            except (DeltaRefusal, KeyError, ValueError):
                cur = "MISSING"
            cr[out] = cur
        rf = x.get("ref") if isinstance(x.get("ref"), dict) else None
        if x.get("origin") == "SOURCE" and rf and rf.get("field") == "citation.value" and x.get("context_ref"):
            _check_cited_amount(desk, plan, x, rf)
    for a in plan.get("actions") or []:                                             # R03-22 W01: sourced action amounts and event evidence
        for s_ in a.get("amount_sources") or []:
            s_["recorded_state"], s_["bound"] = _check_action_amount(desk, plan, a, s_)
        for part, v_ in (a.get("event_support") or {}).items():
            if isinstance(v_, dict) and v_.get("basis") == "SOURCE":
                try:
                    rec = st.get(v_["ref"]["id"], int(v_["ref"]["rev"]))
                except (DeltaRefusal, KeyError, ValueError):
                    raise DeltaRefusal("FPLAN_INPUT", f"{a['id']}: the evidence association {v_['ref'].get('id')} v{v_['ref'].get('rev')} is missing") from None
                cur = CX.check(desk, rec)["state"]
                v_["recorded_state"] = "STALE" if st.history(rec["id"])[-1]["revision"] != int(v_["ref"]["rev"]) else cur
    return plan


def _check_action_amount(desk, plan, a, s_):
    """R03-22 W01: an action amount declared to BE a cited value: the exact association version exists, its question's issuer is the
    action's (or the plan's) entity, its unit equals the plan's money unit, and its value equals the target field exactly
    (Decimal). Returns (current typed state, bound snapshot). Nothing is converted, rescaled or carried across issuers."""
    from v9.delta import citectx as CX, srcrev as SR
    st = R.ResearchStore(desk.root); item = f'{a["id"]}:{s_["target"]}'
    try:
        rec = st.get(s_["id"], int(s_["rev"]))
    except (DeltaRefusal, KeyError, ValueError):
        raise DeltaRefusal("FPLAN_INPUT", f"{item}: the cited association {s_.get('id')} v{s_.get('rev')} is missing") from None
    b = rec["body"]; cit = b.get("citation") or {}; issuer = cited_issuer(desk, b); held_by = a.get("entity") or plan.get("entity")
    if issuer is None:
        raise DeltaRefusal("FPLAN_INPUT", f"{item}: the issuer of the cited value could not be established from its question; it cannot be marked as the cited value")
    if held_by not in issuer:
        raise DeltaRefusal("FPLAN_INPUT", f"{item}: the cited value is {issuer[1]!r}'s ({issuer[0]}); this item belongs to {held_by!r}; nothing is carried across issuers")
    unit = SR._unit_pair(cit.get("unit")); want = F.money_unit(plan["money_unit"])
    if cit.get("value") is None or unit is None or unit != want:
        raise DeltaRefusal("FPLAN_INPUT", f"{item}: the cited value ({cit.get('value')!r}, unit {cit.get('unit')!r}) is not in the plan's money unit {plan['money_unit']!r}; nothing is converted")
    if F._num(a.get(s_["target"]), item) != F._num(cit["value"], item):
        raise DeltaRefusal("FPLAN_INPUT", f"{item}: {s_['target']} is not the cited value {cit['value']} of {s_['id']}@{s_['rev']} (it is {a.get(s_['target'])}); enter the cited value or remove the association")
    cur = CX.check(desk, rec)["state"]
    if st.history(rec["id"])[-1]["revision"] != int(s_["rev"]):
        cur = "STALE"
    fo = b.get("field_origins") or {}; bd = (b.get("binding") or {})
    return cur, {"issuer": list(issuer), "unit": cit.get("unit"), "value": cit.get("value"), "quote": cit.get("quote"), "fact_id": cit.get("fact_id"), "date": cit.get("date"),
                 "measure_origin": fo.get("measure"), "period_origin": fo.get("period_kind")}


def _check_cited_amount(desk, plan, x, rf):
    """R03-19 W03: an item whose amount is declared to BE the cited value must carry exactly that value, in the plan's currency and
    unit scale, from the same association version it is bound to. Nothing is converted or rescaled; a mismatch is refused."""
    from v9.delta import srcrev as SR
    st = R.ResearchStore(desk.root); item = x.get("id") or x.get("key"); cr = x["context_ref"]
    if (rf.get("id"), int(rf.get("rev"))) != (cr.get("id"), int(cr.get("rev"))):
        raise DeltaRefusal("FPLAN_INPUT", f"{item}: the cited value must come from the association version the item is bound to")
    try:
        cit = st.get(cr["id"], int(cr["rev"]))["body"].get("citation") or {}
    except DeltaRefusal:
        raise DeltaRefusal("FPLAN_INPUT", f"{item}: the cited association {cr['id']} v{cr['rev']} is missing") from None
    issuer = cited_issuer(desk, st.get(cr["id"], int(cr["rev"]))["body"]); held_by = x.get("from_entity") if x.get("kind") == "TRANSFER" else x.get("entity")
    held_by = held_by or plan.get("entity")
    if issuer is None:
        raise DeltaRefusal("FPLAN_INPUT", f"{item}: the issuer of the cited value could not be established from its question; it cannot be marked as the cited value")
    if held_by not in issuer:
        raise DeltaRefusal("FPLAN_INPUT", f"{item}: the cited value is {issuer[1]!r}'s ({issuer[0]}); this item belongs to {held_by!r}; nothing is carried across issuers")
    unit = SR._unit_pair(cit.get("unit")); want = F.money_unit(plan["money_unit"])
    if cit.get("value") is None or unit is None or unit != want:
        raise DeltaRefusal("FPLAN_INPUT", f"{item}: the cited value ({cit.get('value')!r}, unit {cit.get('unit')!r}) is not in the plan's money unit {plan['money_unit']!r}; nothing is converted")
    fld = "gross" if "gross" in x and "amount" not in x else "amount"
    if F._num(x.get(fld), item) != F._num(cit["value"], item):
        raise DeltaRefusal("FPLAN_INPUT", f"{item}: the amount {x.get(fld)} is not the cited value {cit['value']}; enter the cited value or untick 'amount is the cited value'")


def cited_issuer(desk, body) -> tuple | None:
    """(ticker, company name) of the question an association answers; None when it cannot be established."""
    from v9.delta import thesis_view as TV
    try:
        tk = TV.store_for(desk).get((body.get("question") or {}).get("tid"))["spec"].get("entity")
        name = (desk.company(tk) or {}).get("name") if tk else None
    except (DeltaRefusal, KeyError, TypeError, AttributeError, OSError):
        return None
    return (tk, name) if tk and name else None


CITED = {"en": {"h": "Amounts that are the cited value", "item": "Item", "kind": "Kind", "assoc": "Association (exact version)", "issuer": "Issuer", "value": "Cited value", "when": "Cited line and date", "rule": "Restrictions or event support",
                "obligation": "obligation", "receipt": "receipt", "transfer": "transfer", "pool": "opening cash",
                "note": "Only the amount comes from the source. For a transfer, the cited amount says how much moves; it never releases restrictions: a release needs its own basis and reference, and a retained restriction stays a label change.",
                "RETAIN": "retained (a label change; no new usable cash)", "RELEASE": "released — basis {b}",
                "note2": "For a financing action, only the named amount comes from the source: its facility or instrument, split basis, capacity, principal and share terms are unchanged, and whether and when the event happens is shown separately (assumed unless evidenced)."},
         "fr": {"h": "Montants égaux à la valeur citée", "item": "Élément", "kind": "Type", "assoc": "Association (version exacte)", "issuer": "Émetteur", "value": "Valeur citée", "when": "Ligne citée et date", "rule": "Restrictions ou réalisation",
                "obligation": "obligation", "receipt": "encaissement", "transfer": "virement", "pool": "trésorerie d'ouverture",
                "note": "Seul le montant vient de la source. Pour un virement, le montant cité indique combien est déplacé ; il ne lève jamais de restriction : une levée exige son propre fondement et sa propre référence, et une restriction conservée reste un changement de libellé.",
                "RETAIN": "conservées (changement de libellé ; aucune trésorerie utilisable nouvelle)", "RELEASE": "levées — fondement {b}",
                "note2": "Pour une opération de financement, seul le montant désigné vient de la source : sa facilité ou son instrument, sa répartition, sa capacité, son principal et ses conditions d'actions sont inchangés, et le fait que l'événement se produise et sa date sont indiqués séparément (supposés sauf preuve)."}}


def _reason_li(r_, res, lang) -> str:
    """R03-22H: a conflict of an explicit amount binding (citectx row '<item>:<field>' with reason AMOUNT_SOURCE_*) is explained as
    such, with the item and its amount field in words; every other reason keeps its wording."""
    code, _, rest = r_.partition(":")
    if code == "SOURCE_CONTEXT_CONFLICT" and ":" in rest:
        row = next((x for x in res.get("source_contexts") or [] if x.get("item") == rest and str(x.get("reason") or "").startswith("AMOUNT_SOURCE_")), None)
        if row:
            item, _, fld = rest.partition(":")
            return f'<li data-reason="{e(r_)}" data-amount-conflict="{e(row["reason"])}">{e(wd(row["reason"], lang))} — {e(item)} ({e(fld)})</li>'
    return f'<li data-reason="{e(r_)}">{e(wd(code, lang))}{(" — " + e(rest)) if rest else ""}</li>'


def _assoc_link(body, aid, rev, iss, lang) -> str:
    """R03-25: the association version as a link to its own page (field-by-field check, the cited cell and its document)."""
    txt = e(f"{aid} v{rev}"); q_ = (body or {}).get("question") or {}
    if not (q_.get("tid") and iss):
        return txt
    return f'<a data-assoc-link="{e(aid)}@{e(rev)}" href="{e(K.href("/thesis/context", lang, {"company": iss[0], "tid": q_["tid"], "v": q_.get("version"), "cc": aid, "ccrev": rev}))}">{txt}</a>'

def cited_html(desk, plan, lang) -> str:
    """R03-21 W02: every item whose amount is declared to BE a cited value, with the exact association version, issuer, value,
    unit, cited line/date and (for a transfer) its separate restriction rule. Display only; the checks are in bind_contexts."""
    L_ = CITED["fr" if lang == "fr" else "en"]; st = R.ResearchStore(desk.root); rows = []
    kinds = [("pool", (plan.get("opening") or {}).get("pools") or []), ("obligation", plan.get("obligations") or []), ("receipt", plan.get("receipts") or []), ("transfer", [a for a in plan.get("actions") or [] if a.get("kind") == "TRANSFER"])]
    for kind, xs in kinds:
        for x in xs:
            rf = x.get("ref") if isinstance(x.get("ref"), dict) else None
            if x.get("origin") != "SOURCE" or not rf or rf.get("field") != "citation.value":
                continue
            try:
                b = st.get(rf["id"], int(rf["rev"]))["body"]; cit = b.get("citation") or {}; loc = b.get("locator") or {}; iss = cited_issuer(desk, b)
            except (DeltaRefusal, KeyError, ValueError):
                b, cit, loc, iss = {}, {}, {}, None
            rule = ""
            if kind == "transfer":
                rr = x.get("restriction_rule") or {}; rk = "RELEASE" if rr.get("kind") in ("RELEASE", "CHANGE") else "RETAIN"
                rule = L_[rk].format(b=wd(rr.get("basis") or "UNKNOWN", lang))
            fld = "gross" if "gross" in x and "amount" not in x else "amount"
            rows.append([e(x.get("id") or x.get("key")), e(L_[kind]), _assoc_link(b, rf["id"], rf["rev"], iss, lang), e(" · ".join(v for v in (iss or ("?", "?")) if v)),
                         f'<span data-cited-value="{e(x.get("id") or x.get("key"))}">{num(cit.get("value"), lang)} {e(cit.get("unit") or "")}</span>' + _not_cited(x.get(fld), cit.get("value"), x.get("id") or x.get("key"), lang),
                         e(" · ".join(v for v in (loc.get("row_label"), ", ".join(loc.get("headers") or [])) if v) or "—"), e(rule or "—")])
    for x in F.amount_source_rows(plan) if F.has_v3_rules(plan) else []:            # R03-22 W01: sourced financing-action amounts
        try:
            b = st.get(x["ref"]["id"], int(x["ref"]["rev"]))["body"]; cit = b.get("citation") or {}; loc = b.get("locator") or {}; iss = cited_issuer(desk, b)
        except (DeltaRefusal, KeyError, ValueError):
            b, cit, loc, iss = {}, {}, {}, None
        sup = x["support"]["labels"]["fr" if lang == "fr" else "en"]
        if lang == "fr":                                                        # R03-44 yj (R0343-XL-ENGINE-FR): fplan.SUPPORT_LABELS, generated per result; page typography only
            sup = [_frtypo.fr(l_) if l_ in F.SUPPORT_LABELS["fr"].values() else l_ for l_ in sup]
        rows.append([e(f'{x["action"]}'), e(f'{wd(x["kind"], lang)} · {x["target"]}'), _assoc_link(b, x["ref"]["id"], x["ref"]["rev"], iss, lang), e(" · ".join(v for v in (iss or ("?", "?")) if v)),
                     f'<span data-cited-value="{e(x["action"])}:{e(x["target"])}">{num(cit.get("value"), lang)} {e(cit.get("unit") or "")}</span>' + _not_cited(next((a.get(x["target"]) for a in plan.get("actions") or [] if a.get("id") == x["action"]), None), cit.get("value"), f'{x["action"]}:{x["target"]}', lang),
                     e(" · ".join(v for v in (loc.get("row_label"), ", ".join(loc.get("headers") or [])) if v) or "—"),
                     f'<span data-support="{e(x["action"])}">{e(_frtypo.sep(lang).join(sup) or "—")}</span>'])
    chron = chronology_html(plan, lang)
    if not rows:
        return chron
    return chron + (f'<section data-cited="1"><h3>{e(L_["h"])}</h3>' + K.table(L_["h"], [L_["item"], L_["kind"], L_["assoc"], L_["issuer"], L_["value"], L_["when"], L_["rule"]], rows, numeric_from=9)
            + f'<p class="mut">{e(L_["note"])}</p>' + (f'<p class="mut">{e(L_["note2"])}</p>' if F.has_v3_rules(plan) else "") + '</section>')


def _not_cited(amount, cited, key, lang) -> str:
    """R03-22H: a plan saved by an older runtime (or an older workbook return) can hold an amount that is not its cited value.
    Display only: the row then says so, with both numbers; the source claim itself is withheld by fplan/citectx."""
    try:
        same = amount is not None and cited is not None and F._num(amount, "amount") == F._num(cited, "cited")
    except DeltaRefusal:
        same = False
    if same:
        return ""
    msg = (f" — ce plan contient {amount}\u00a0: ce n’est pas la valeur citée\u00a0; la source ne l’étaye pas" if lang == "fr" else f" — this plan holds {amount}: not the cited value; the source does not support it")
    return f'<strong data-amount-conflict="{e(key)}">{e(msg)}</strong>'


def chronology_html(plan, lang) -> str:
    """R03-22 A01.04: each financing action's announcement, pricing, closing, exercise and expiry as separate dated events."""
    rows_ = F.chronology_rows(plan) if F.has_v3_rules(plan) else []
    if not rows_:
        return ""
    fr = lang == "fr"; lab = F.CHRONO_LABELS["fr" if fr else "en"]
    body = [[e(x["action"]), e(" → ".join(f'{lab[ev["event"]]} {ev["date"]}' + (f' ({"source" if ev["basis"] == "SOURCE" else ("supposé" if fr else "assumed")})') for ev in x["events"])),
             e(x["settlement_date"] or "—"), e((x["note"] and ("annoncé ou prix fixé seulement\u00a0: aucune clôture ni exercice\u00a0; la trésorerie ne compte que selon le calendrier indiqué de l’opération" if fr else x["note"])) or ("—"))] for x in rows_]
    h = "Chronologie des événements" if fr else "Event chronology"
    return (f'<section data-chronology="1"><h3>{e(h)}</h3>' + K.table(h, ["Opération" if fr else "Action", "Événements" if fr else "Events", "Date de règlement (trésorerie)" if fr else "Settlement (cash) date", "Remarque" if fr else "Note"], body, numeric_from=9) + "</section>")


def _plans(desk, pid):
    return [r for r in R.ResearchStore(desk.root).current("FUNDING_PLAN") if r["body"].get("project") == pid]


def _nav(lang, pid, plan=None):
    items = [("/project/funding", t("h", lang), {}), ("/project/funding/compare", t("compare", lang), {}), ("/project/funding/recovery", t("recovery", lang), {"plan": plan} if plan else {}), ("/project/funding/inverse", ti("h", lang), {"plan": plan} if plan else {}),
             ("/project/sensitivity", "Sensibilité" if lang == "fr" else "Sensitivity", {"plan": plan} if plan else {}), ("/project/fork", t("fork", lang), {})]          # R03-38 W04: sensitivity was reachable only from revisions
    return '<nav aria-label="funding">' + " · ".join(V.a(p, lang, txt, pid=pid, **kw) for p, txt, kw in items) + "</nav>"


def _reading_links(lang, pid, plan_id):
    """R03-48 wf: the three read-only readings of a saved plan (nothing saved; fterms_view)."""
    from v9.delta import fterms_view as FT
    return " · ".join(V.a(p_, lang, FT.w_(k, lang), pid=pid, plan=plan_id) for p_, k in (("/project/funding/debt", "debt"), ("/project/funding/dilution", "dilution"), ("/project/funding/stress", "stress"), ("/project/funding/search", "search"), ("/project/funding/undated", "undated")))


def _back(lang, pid):
    return f'<p>{V.a("/project/funding", lang, t("h", lang), pid=pid)} · {V.a("/project", lang, t("back", lang), pid=pid)}</p>'


# ---------------------------------------------------------------- form <-> plan
def _loc(v, lang):
    """A canonical decimal shown for editing in the page's locale (no grouping, so it parses back unchanged)."""
    if v in (None, ""):
        return ""
    s_ = str(v)
    return s_.replace(".", ",") if lang == "fr" else s_


def _uses_text(u):
    return u if isinstance(u, str) else ", ".join(u or [])


def _uses_parse(s_):
    s_ = (s_ or "").strip()
    if not s_ or s_.upper() == "UNKNOWN":
        return F.UNKNOWN_USES
    if s_.upper() == "ANY":
        return F.ANY
    return [x.strip() for x in s_.split(",") if x.strip()]


def plan_to_form(plan: dict, lang: str) -> dict:
    f = {"fp_label": plan.get("label") or "", "fp_unit": plan.get("money_unit") or "USD millions", "fp_entity": plan.get("entity") or "", "fp_share_class": plan.get("share_class") or "", "fp_share_unit": plan.get("share_unit") or "millions of shares",
         "fp_opening_shares": _loc(plan.get("opening_shares"), lang), "fp_asof": (plan.get("opening") or {}).get("as_of") or "", "fp_horizon": plan.get("horizon_end") or "", "fp_sameday": (plan.get("ordering") or {}).get("same_day") or "UNKNOWN",
         "fp_sameday_basis": (plan.get("ordering") or {}).get("basis") or "ASSUMPTION", "fp_omitted": ", ".join((plan.get("operating_uses") or {}).get("omitted") or []) if isinstance((plan.get("operating_uses") or {}).get("omitted"), list) else "",
         "fp_next_none": "1" if (plan.get("next_obligation_beyond_horizon") or {}).get("state") == "NONE_LISTED" else "", "fp_expected": "1" if (plan.get("scenarios") or {}).get("expected_close") else "", "fp_fictional": "1" if plan.get("fictional") else "",
         "fp_semantics": F.sem(plan), "fp_precedence": "\n".join(f"{a} after {b}" for a, b in (plan.get("ordering") or {}).get("precedence") or [])}

    def cx(prefix, x):
        if x.get("context_ref"):
            f[prefix + "ctx"] = f'{x["context_ref"]["id"]}@{x["context_ref"]["rev"]}'
            if x.get("origin") == "SOURCE" and (x.get("ref") or {}).get("field") == "citation.value":
                f[prefix + "ctxsrc"] = "1"
        if x.get("context_detached"):
            f[prefix + "ctx"] = f'{x["context_detached"]["id"]}@{x["context_detached"]["rev"]}'; f[prefix + "ctxdetach"] = "1"
    for n, p in enumerate((plan.get("opening") or {}).get("pools") or [], 1):
        f.update({f"fp_pl_{n}_key": p["key"], f"fp_pl_{n}_amount": _loc(p.get("amount"), lang), f"fp_pl_{n}_uses": _uses_text(p.get("permitted_uses")), f"fp_pl_{n}_entity": p.get("entity") or "", f"fp_pl_{n}_currency": p.get("currency") or ""}); cx(f"fp_pl_{n}_", p)   # R03-49 wf (R0349-WF-FX-EDIT-01): the currency survives an edit
    for n, o in enumerate(plan.get("obligations") or [], 1):
        f.update({f"fp_ob_{n}_id": o["id"], f"fp_ob_{n}_date": o.get("date") or "", f"fp_ob_{n}_amount": _loc(o.get("amount"), lang), f"fp_ob_{n}_use": o.get("use") or "", f"fp_ob_{n}_entity": o.get("entity") or "", f"fp_ob_{n}_currency": o.get("currency") or "",
                  f"fp_ob_{n}_on": o.get("instrument") or "" if o.get("instrument_role") == "INTEREST" else "", f"fp_ob_{n}_ibasis": (o.get("interest_basis") or {}).get("kind") or ""}); cx(f"fp_ob_{n}_", o)
    for n, r_ in enumerate(plan.get("receipts") or [], 1):
        f.update({f"fp_rc_{n}_id": r_["id"], f"fp_rc_{n}_date": r_.get("date") or "", f"fp_rc_{n}_amount": _loc(r_.get("amount"), lang), f"fp_rc_{n}_uses": _uses_text(r_.get("permitted_uses")), f"fp_rc_{n}_timing": r_.get("timing") or "CONFIRMED", f"fp_rc_{n}_currency": r_.get("currency") or ""}); cx(f"fp_rc_{n}_", r_)
    for n, x in enumerate(plan.get("facilities") or [], 1):
        f.update({f"fp_fa_{n}_id": x["id"], f"fp_fa_{n}_kind": x["kind"], f"fp_fa_{n}_capacity": _loc(x.get("capacity"), lang), f"fp_fa_{n}_expiry": x.get("expiry") or "", f"fp_fa_{n}_confirmed": "no" if x.get("confirmed") is False else "yes", f"fp_fa_{n}_rule": (x.get("reborrow_rule") or {}).get("text") or ""})
    for n, x in enumerate(plan.get("instruments") or [], 1):
        cv = x.get("conversion") or {}
        f.update({f"fp_in_{n}_id": x["id"], f"fp_in_{n}_principal": _loc(x.get("principal"), lang), f"fp_in_{n}_cform": cv.get("form") or "PRICE", f"fp_in_{n}_cvalue": _loc(cv.get("value"), lang), f"fp_in_{n}_policy": x.get("share_policy") or "",
                  f"fp_in_{n}_partial": "yes" if (x.get("partial_settlement") or {}).get("permitted") else "no", f"fp_in_{n}_maturity": (x.get("maturity") or {}).get("date") or "", f"fp_in_{n}_features": ", ".join(x.get("features") or [])})
    for n, a in enumerate([a for a in plan.get("actions") or [] if a["kind"] == "TRANSFER"], 1):
        rr = a.get("restriction_rule") or {}; rk = "RELEASE" if rr.get("kind") in ("RELEASE", "CHANGE") else "RETAIN"
        f.update({f"fp_tr_{n}_id": a["id"], f"fp_tr_{n}_date": a.get("date") or "", f"fp_tr_{n}_amount": _loc(a.get("amount"), lang), f"fp_tr_{n}_from": a.get("from_pool") or "", f"fp_tr_{n}_fuses": _uses_text(a.get("from_uses")),
                  f"fp_tr_{n}_to": a.get("to_pool") or "", f"fp_tr_{n}_tentity": ("?" if a.get("to_entity", "") is None else (a.get("to_entity") or "")) if a.get("to_entity") != a.get("from_entity") else "", f"fp_tr_{n}_currency": a.get("currency") or "",
                  f"fp_tr_{n}_rrule": rk, f"fp_tr_{n}_rbasis": rr.get("basis") or "", f"fp_tr_{n}_nuses": _uses_text(rr.get("new_uses")) if rk == "RELEASE" else "", f"fp_tr_{n}_rref": rr.get("ref") or "", f"fp_tr_{n}_rtext": rr.get("text") or ""}); cx(f"fp_tr_{n}_", a)
    for sec, coll in (("ac", "actions"), ("op", "options")):
        for n, a in enumerate([a for a in plan.get(coll) or [] if a["kind"] != "TRANSFER"], 1):
            fee = a.get("fee") or {}
            amt = a.get("gross") if a["kind"] in ("DRAW", "EQUITY") else (a.get("amount") if a["kind"] == "REPAY" else a.get("principal"))
            f.update({f"fp_{sec}_{n}_id": a["id"], f"fp_{sec}_{n}_kind": a["kind"], f"fp_{sec}_{n}_date": a.get("date") or "", f"fp_{sec}_{n}_amount": _loc(amt, lang), f"fp_{sec}_{n}_fee": _loc(fee.get("amount"), lang), f"fp_{sec}_{n}_feepct": _loc(fee.get("percent"), lang),
                      f"fp_{sec}_{n}_ref": a.get("facility") or a.get("instrument") or "", f"fp_{sec}_{n}_timing": a.get("timing") or "CONFIRMED", f"fp_{sec}_{n}_uses": _uses_text(a.get("permitted_uses")) if a["kind"] in ("DRAW", "EQUITY") else "",
                      f"fp_{sec}_{n}_price": _loc(a.get("price"), lang), f"fp_{sec}_{n}_cash": _loc(a.get("cash_principal"), lang), f"fp_{sec}_{n}_share": _loc(a.get("share_principal"), lang), f"fp_{sec}_{n}_interest": _loc(a.get("interest"), lang), f"fp_{sec}_{n}_basis": a.get("basis") or "HYPOTHETICAL_FIXED_SPLIT"})
            if sec == "ac":
                f[f"fp_ac_{n}_ftiming"] = fee.get("timing") or "WITHHELD"; f[f"fp_ac_{n}_ibasis"] = (a.get("interest_basis") or {}).get("kind") or ""; cx(f"fp_ac_{n}_", a)
                f[f"fp_ac_{n}_total"] = _loc(a.get("total_principal"), lang)                        # R03-22 W01: amount sources and event evidence
                for s_ in a.get("amount_sources") or []:
                    fld = {"cash_principal": "srccash", "share_principal": "srcshare", "total_principal": "srctotal"}.get(s_["target"], "srcamt")
                    f[f"fp_ac_{n}_{fld}"] = f'{s_["id"]}@{s_["rev"]}'
                for ev in a.get("chronology") or []:
                    f[f"fp_ac_{n}_" + {"ANNOUNCEMENT": "evann", "PRICING": "evprc", "CLOSING": "evcls", "EXERCISE": "evexr", "EXPIRY": "evexp"}[ev["event"]]] = ev["date"]
                for part, fld in (("occurrence", "occref"), ("date", "dateref")):
                    v_ = (a.get("event_support") or {}).get(part) or {}
                    if v_.get("basis") == "SOURCE":
                        f[f"fp_ac_{n}_{fld}"] = f'{v_["ref"]["id"]}@{v_["ref"]["rev"]}'
    return f


def _rows_in(q, sec):
    ns = set()
    for k in q:
        if k.startswith(f"fp_{sec}_"):
            p = k.split("_")
            if len(p) >= 4 and p[2].isdecimal():
                ns.add(int(p[2]))
    return sorted(ns)


def carry_base(desk, plan: dict, q: dict) -> dict:
    """R0325-EDIT-02: an edit of an exact saved revision keeps what this editor cannot show, so an unchanged Preview+Save never drops it:
    item labels (by item id; the editor writes the id as the label), the included operating uses, the next-obligation statement when the
    form's 'none listed' box agrees with it, and the omitted-uses list when its text is unchanged (no re-split at commas), each receipt's pool and the
    fictional flag. Everything the
    form does show still comes from the form. A new plan (no plan id and revision) is returned unchanged."""
    pid_, rev = q1(q, "plan"), q1(q, "rev")
    if not (pid_ and rev.isdecimal()):
        return plan
    try:
        base = F.plan_body(R.ResearchStore(desk.root).get(pid_, int(rev)))
    except (DeltaRefusal, KeyError, ValueError):
        return plan
    def relabel(new_items, old_items, key):
        old = {x.get(key): x.get("label") for x in old_items or [] if isinstance(x, dict)}
        for x in new_items or []:
            ol = old.get(x.get(key))
            if ol and x.get("label") in (None, "", x.get(key)) and ol != x.get(key):
                x["label"] = ol
    for coll in ("obligations", "receipts", "actions", "options", "facilities", "instruments"):
        relabel(plan.get(coll), base.get(coll), "id")
    if base.get("sensitivity") and "sensitivity" not in plan:              # R0327-SENS-02: the declared sensitivity domain is not on this form; keep it
        plan["sensitivity"] = copy.deepcopy(base["sensitivity"])
    if plan.get("semantics") == F.SEMANTICS_V4S == base.get("semantics"):    # R03-49 wf: the saved reading rules (own form on the plan page) survive an edit
        for k in F.STATED_FIELDS + F.SAVED_EXTRA:                             # R03-49 wx: saved undated bounds survive an edit too
            if base.get(k) is not None and k not in plan:
                plan[k] = copy.deepcopy(base[k])
    relabel((plan.get("opening") or {}).get("pools"), (base.get("opening") or {}).get("pools"), "key")
    bu, nu = base.get("operating_uses") or {}, plan.setdefault("operating_uses", {"included": [], "omitted": []})
    if not nu.get("included") and bu.get("included"):
        nu["included"] = copy.deepcopy(bu["included"])
    if isinstance(bu.get("omitted"), list) and ", ".join(bu["omitted"]) == ", ".join(nu.get("omitted") or []):
        nu["omitted"] = list(bu["omitted"])
    bpool = {x.get("id"): ("pool" in x, x.get("pool")) for x in base.get("receipts") or [] if isinstance(x, dict)}    # receipts: the editor shows no pool
    for x in plan.get("receipts") or []:
        if x.get("id") in bpool:
            had, v_ = bpool[x["id"]]
            if had:
                x["pool"] = v_
            else:
                x.pop("pool", None)
    if "fictional" not in plan and "fictional" in base:
        plan["fictional"] = base["fictional"]
    if base.get("migration") and "migration" not in plan and plan.get("semantics") == base.get("semantics"):    # R03-32: an exact draft keeps its transition statement
        plan["migration"] = copy.deepcopy(base["migration"])
    bn = base.get("next_obligation_beyond_horizon")
    if plan.get("next_obligation_beyond_horizon") is None and isinstance(bn, dict) and bn.get("state") != "NONE_LISTED":
        plan["next_obligation_beyond_horizon"] = copy.deepcopy(bn)
    return plan

def plan_from_form(q: dict, lang: str) -> dict:
    """The plan the form describes. Amounts are parsed under the page's locale rule; an ambiguous number is refused with its field."""
    g = lambda k: q1(q, k).strip()

    def n_(k, what):
        v = g(k)
        if v == "":
            return None
        try:
            return F.parse_amount(v, lang)
        except DeltaRefusal:
            raise DeltaRefusal("FPLAN_NUMBER", f"{what}: {v!r}") from None
    unit = g("fp_unit") or "USD millions"; ccy = F.money_unit(unit)[0]; ent = g("fp_entity") or None
    v1 = g("fp_semantics") == F.SEMANTICS_V1 and not g("fp_migrate") and not g("fp_exact")   # an R03-15 plan keeps its rules unless the user opts in
    sem_ = F.SEMANTICS_V1 if v1 else F.SEMANTICS
    exact = not g("fp_semantics") or g("fp_semantics") in (F.SEMANTICS_V4, F.SEMANTICS_V4S) or bool(g("fp_exact"))   # R03-32: a new draft is exact; a recorded plan only by explicit opt-in

    def ctx_of(prefix, x):
        v = g(prefix + "ctx")
        if not v:
            return x
        if "@" not in v or not v.rsplit("@", 1)[1].isdecimal():
            raise DeltaRefusal("FPLAN_INPUT", f"{x.get('id') or x.get('key')}: choose a saved association version")
        cid, rev = v.rsplit("@", 1)
        if g(prefix + "ctxdetach"):
            x["context_detached"] = {"id": cid, "rev": int(rev)}; x["origin"] = "ASSUMPTION"
        else:
            x["context_ref"] = {"id": cid, "rev": int(rev)}
            if g(prefix + "ctxsrc"):                                                     # R03-19 W03: the amount IS the cited value (checked in bind_contexts)
                if prefix.startswith("fp_ac_"):                                          # R03-21 W02: an action's ref already names its facility/instrument or split basis
                    raise DeltaRefusal("FPLAN_INPUT", f"{x.get('id')}: a financing action's amount is not marked as the cited value through its source context (its reference names a "
                                       "facility, instrument or split basis); use 'Amount is the cited value of (association)' on the action, or keep the context as support only")
                x["origin"] = "SOURCE"; x["ref"] = {"id": cid, "rev": int(rev), "field": "citation.value"}
        return x

    def ibasis(k):
        b = g(k)
        return {"kind": b, "origin": "ASSUMPTION"} if b else None
    prec = []
    for line in (q1(q, "fp_precedence") or "").replace("\r", "").split("\n"):
        line = line.strip()
        if not line:
            continue
        parts = [x.strip() for x in __import__("re").split(r"\s+(?:after|après|apres)\s+", line, maxsplit=1, flags=__import__("re").I)]
        if len(parts) != 2 or not all(parts):
            raise DeltaRefusal("FPLAN_INPUT", f"stated order {line!r}: write one per line as LATER after EARLIER")
        prec.append(parts)
    plan = {"schema": F.SCHEMA, "semantics": sem_, "label": R.clean_text(g("fp_label") or "Funding plan", 160), "money_unit": unit, "currency": ccy, "share_unit": g("fp_share_unit") or "millions of shares", "share_class": g("fp_share_class") or None,
            "entity": ent, "opening_shares": n_("fp_opening_shares", t("opening_shares", lang)), "horizon_end": g("fp_horizon") or None, "opening": {"as_of": g("fp_asof") or None, "pools": []},
            "operating_uses": {"included": [], "omitted": [x.strip() for x in g("fp_omitted").split(",") if x.strip()]}, "next_obligation_beyond_horizon": {"state": "NONE_LISTED", "checked": True} if g("fp_next_none") else None,
            "ordering": {"same_day": g("fp_sameday") or "UNKNOWN"} | ({"basis": g("fp_sameday_basis") or "ASSUMPTION"} if g("fp_sameday") in F.ORDERS else {}) | ({"precedence": prec} if prec else {}), "obligations": [], "receipts": [], "facilities": [], "instruments": [], "actions": [], "options": []}
    if g("fp_fictional"):
        plan["fictional"] = True
    if g("fp_expected"):
        plan["scenarios"] = {"expected_close": True}
    for n in _rows_in(q, "pl"):
        if not any(g(f"fp_pl_{n}_{f}") for f in ("key", "amount")):
            continue
        plan["opening"]["pools"].append(ctx_of(f"fp_pl_{n}_", {"key": g(f"fp_pl_{n}_key") or f"pool{n}", "label": g(f"fp_pl_{n}_key") or f"pool{n}", "amount": n_(f"fp_pl_{n}_amount", t("amount", lang)) or "0", "entity": g(f"fp_pl_{n}_entity") or ent, "permitted_uses": _uses_parse(g(f"fp_pl_{n}_uses")), "origin": "ASSUMPTION"}
                                                          | ({"currency": g(f"fp_pl_{n}_currency").upper()} if g(f"fp_pl_{n}_currency") else {})))
    for n in _rows_in(q, "ob"):
        if not any(g(f"fp_ob_{n}_{f}") for f in ("date", "amount")):
            continue
        o = {"id": g(f"fp_ob_{n}_id") or f"O{n}", "date": g(f"fp_ob_{n}_date") or None, "amount": n_(f"fp_ob_{n}_amount", t("amount", lang)), "use": g(f"fp_ob_{n}_use") or "debt", "entity": g(f"fp_ob_{n}_entity") or ent, "label": g(f"fp_ob_{n}_id") or f"O{n}", "origin": "ASSUMPTION"}
        if g(f"fp_ob_{n}_currency"):
            o["currency"] = g(f"fp_ob_{n}_currency").upper()
        if g(f"fp_ob_{n}_on"):
            o["instrument"] = g(f"fp_ob_{n}_on"); o["instrument_role"] = "INTEREST"
            if ibasis(f"fp_ob_{n}_ibasis"):
                o["interest_basis"] = ibasis(f"fp_ob_{n}_ibasis")
        plan["obligations"].append(ctx_of(f"fp_ob_{n}_", o))
    for n in _rows_in(q, "rc"):
        if not any(g(f"fp_rc_{n}_{f}") for f in ("date", "amount")):
            continue
        plan["receipts"].append(ctx_of(f"fp_rc_{n}_", {"id": g(f"fp_rc_{n}_id") or f"R{n}", "date": g(f"fp_rc_{n}_date") or None, "amount": n_(f"fp_rc_{n}_amount", t("amount", lang)), "pool": "ops", "entity": ent, "permitted_uses": _uses_parse(g(f"fp_rc_{n}_uses")), "timing": g(f"fp_rc_{n}_timing") or "CONFIRMED", "label": g(f"fp_rc_{n}_id") or f"R{n}", "origin": "ASSUMPTION"}
                                                    | ({"currency": g(f"fp_rc_{n}_currency").upper()} if g(f"fp_rc_{n}_currency") else {})))
    for n in _rows_in(q, "fa"):
        if not g(f"fp_fa_{n}_id"):
            continue
        x = {"id": g(f"fp_fa_{n}_id"), "kind": g(f"fp_fa_{n}_kind") or "NON_REVOLVING", "capacity": n_(f"fp_fa_{n}_capacity", t("capacity", lang)), "outstanding": "0", "expiry": g(f"fp_fa_{n}_expiry") or None, "origin": "ASSUMPTION"}
        if g(f"fp_fa_{n}_confirmed") == "no":
            x["confirmed"] = False
        if x["kind"] == "REVOLVING":
            x["limit"] = x["capacity"]; x["reborrow_rule"] = {"basis": "ASSUMPTION", "text": g(f"fp_fa_{n}_rule")} if g(f"fp_fa_{n}_rule") else None
        plan["facilities"].append(x)
    for n in _rows_in(q, "in"):
        if not g(f"fp_in_{n}_id"):
            continue
        x = {"id": g(f"fp_in_{n}_id"), "label": g(f"fp_in_{n}_id"), "principal": n_(f"fp_in_{n}_principal", t("principal", lang)), "features": [f_.strip().upper() for f_ in g(f"fp_in_{n}_features").split(",") if f_.strip()], "origin": "ASSUMPTION",
             "share_policy": g(f"fp_in_{n}_policy") or None, "conversion": {"form": g(f"fp_in_{n}_cform") or "PRICE", "value": n_(f"fp_in_{n}_cvalue", t("cvalue", lang)), "origin": "ASSUMPTION"} if g(f"fp_in_{n}_cvalue") else None}
        if g(f"fp_in_{n}_partial") == "yes":
            x["partial_settlement"] = {"permitted": True, "origin": "ASSUMPTION"}
        if g(f"fp_in_{n}_maturity"):
            x["maturity"] = {"date": g(f"fp_in_{n}_maturity"), "origin": "ASSUMPTION"}
        plan["instruments"].append(x)
    for sec, coll in (("ac", "actions"), ("op", "options")):
        for n in _rows_in(q, sec):
            k = g(f"fp_{sec}_{n}_kind")
            if not k or not any(g(f"fp_{sec}_{n}_{f}") for f in ("date", "amount", "cash", "share")):
                continue
            a = {"id": g(f"fp_{sec}_{n}_id") or f"{sec.upper()}{n}", "kind": k, "date": g(f"fp_{sec}_{n}_date") or None, "entity": ent, "label": g(f"fp_{sec}_{n}_id") or f"{sec.upper()}{n}", "origin": "ASSUMPTION", "use": "debt"}
            amt = n_(f"fp_{sec}_{n}_amount", t("amount", lang)); ref = g(f"fp_{sec}_{n}_ref")
            if k in ("DRAW", "EQUITY"):
                fee = n_(f"fp_{sec}_{n}_fee", t("fee", lang)); pct = n_(f"fp_{sec}_{n}_feepct", t("feepct", lang))
                a.update({"gross": amt, "fee": {"percent": pct} if pct is not None else {"amount": fee or "0"}, "timing": g(f"fp_{sec}_{n}_timing") or "CONFIRMED", "pool": "ops", "permitted_uses": _uses_parse(g(f"fp_{sec}_{n}_uses") or "ANY")})
                if g(f"fp_{sec}_{n}_ftiming") and g(f"fp_{sec}_{n}_ftiming") != "WITHHELD":
                    a["fee"]["timing"] = g(f"fp_{sec}_{n}_ftiming")
                if k == "DRAW":
                    a["facility"] = ref
                else:
                    a["price"] = n_(f"fp_{sec}_{n}_price", t("price", lang)); a["share_class"] = plan["share_class"]
            elif k == "REPAY":
                a.update({"facility": ref, "amount": amt})
            elif k in ("REDEEM", "CONVERT"):
                a.update({"instrument": ref, "principal": amt})
                if g(f"fp_{sec}_{n}_interest"):
                    a["interest"] = n_(f"fp_{sec}_{n}_interest", t("interest", lang))
                    if ibasis(f"fp_{sec}_{n}_ibasis"):
                        a["interest_basis"] = ibasis(f"fp_{sec}_{n}_ibasis")
            elif k == "MIXED":
                a.update({"instrument": ref, "cash_principal": n_(f"fp_{sec}_{n}_cash", t("cash", lang)), "share_principal": n_(f"fp_{sec}_{n}_share", t("share", lang)), "basis": g(f"fp_{sec}_{n}_basis") or "HYPOTHETICAL_FIXED_SPLIT"})
                if g(f"fp_{sec}_{n}_interest"):
                    a["interest"] = n_(f"fp_{sec}_{n}_interest", t("interest", lang))
                    if ibasis(f"fp_{sec}_{n}_ibasis"):
                        a["interest_basis"] = ibasis(f"fp_{sec}_{n}_ibasis")
            if sec == "ac":
                _action_sources(g, n_, f"fp_ac_{n}_", a, k, lang)
            plan[coll].append(ctx_of(f"fp_{sec}_{n}_", a) if sec == "ac" else a)
    if any(a.get(f_) is not None for a in plan["actions"] for f_ in F.V3_FIELDS):
        if v1:
            raise DeltaRefusal("FPLAN_SEMANTICS", "amount sources need the current rules: tick 'read under the current rules' (migrate) first; nothing was run")
        plan["semantics"] = F.SEMANTICS_V3
    if exact:
        plan["semantics"] = F.SEMANTICS_V4
        if g("fp_semantics") == F.SEMANTICS_V4S:                             # R03-49 wf: an edit of a plan with saved reading rules stays /4.1 (carry_base keeps the rules)
            plan["semantics"] = F.SEMANTICS_V4S
        elif g("fp_semantics") and g("fp_semantics") != F.SEMANTICS_V4:      # the explicit transition of a recorded plan is stated in the new draft
            plan["migration"] = {"semantics_from": g("fp_semantics"), "semantics_to": F.SEMANTICS_V4, "precision_from": F.PRECISION_LEGACY, "precision_to": F.PRECISION_EXACT,
                                 "note": "explicit opt-in: a new draft under the exact calculation contract; the recorded versions and their results are unchanged"}
    for n in _rows_in(q, "tr"):
        if not any(g(f"fp_tr_{n}_{f}") for f in ("date", "amount")):
            continue
        rk = g(f"fp_tr_{n}_rrule") or "RETAIN"
        if v1:
            rule = {"kind": "RETAIN"} if rk == "RETAIN" else {"kind": "CHANGE", "basis": g(f"fp_tr_{n}_rbasis") or None, "ref": g(f"fp_tr_{n}_rref") or None, "new_uses": _uses_parse(g(f"fp_tr_{n}_nuses"))}
        else:
            rule = {"kind": "RETAIN"} if rk == "RETAIN" else {"kind": "RELEASE", "basis": g(f"fp_tr_{n}_rbasis") or None, "new_uses": _uses_parse(g(f"fp_tr_{n}_nuses")), **({"ref": g(f"fp_tr_{n}_rref")} if g(f"fp_tr_{n}_rref") else {}), **({"text": g(f"fp_tr_{n}_rtext")} if g(f"fp_tr_{n}_rtext") else {})}
        te = g(f"fp_tr_{n}_tentity")
        a = {"id": g(f"fp_tr_{n}_id") or f"T{n}", "kind": "TRANSFER", "date": g(f"fp_tr_{n}_date") or None, "amount": n_(f"fp_tr_{n}_amount", t("amount", lang)), "from_pool": g(f"fp_tr_{n}_from") or None, "from_entity": ent,
             "from_uses": _uses_parse(g(f"fp_tr_{n}_fuses")), "to_pool": g(f"fp_tr_{n}_to") or None, "to_entity": (None if te == "?" else (te or ent)), "currency": (g(f"fp_tr_{n}_currency") or ccy).upper(), "restriction_rule": rule,
             "label": g(f"fp_tr_{n}_id") or f"T{n}", "origin": "ASSUMPTION"}
        plan["actions"].append(ctx_of(f"fp_tr_{n}_", a))
    return plan


def _assoc(v, what):
    if "@" not in v or not v.rsplit("@", 1)[1].isdecimal():
        raise DeltaRefusal("FPLAN_INPUT", f"{what}: choose a saved association version")
    cid, rev = v.rsplit("@", 1)
    return {"id": cid, "rev": int(rev)}


def _action_sources(g, n_, prefix, a, k, lang):
    """R03-22 W01: a financing action's sourced amounts (one association version per allowed target) and the separate
    evidence of its occurrence and date. Nothing here touches the action's facility/instrument, split basis or origin."""
    aid = a["id"]; srcs = []
    if g(prefix + "total"):
        if k != "MIXED":
            raise DeltaRefusal("FPLAN_INPUT", f"{aid}: total_principal is sourced only on a mixed settlement")
        a["total_principal"] = n_(prefix + "total", t("total", lang))
    if g(prefix + "srcamt"):
        if k == "MIXED":
            raise DeltaRefusal("FPLAN_INPUT", f"{aid}: a mixed settlement's amounts are sourced per part (cash, shares, stated total); choose the association of each part")
        srcs.append(dict(_assoc(g(prefix + "srcamt"), aid), target=PRIMARY_TARGET[k], field="citation.value"))
    for fld, tgt in (("srccash", "cash_principal"), ("srcshare", "share_principal"), ("srctotal", "total_principal")):
        if g(prefix + fld):
            if k != "MIXED":
                raise DeltaRefusal("FPLAN_INPUT", f"{aid}: {tgt} is sourced only on a mixed settlement")
            srcs.append(dict(_assoc(g(prefix + fld), aid), target=tgt, field="citation.value"))
    if srcs:
        a["amount_sources"] = srcs
    ch = [{"event": ev, "date": g(prefix + fld), "basis": "ASSUMED"} for ev, fld in (("ANNOUNCEMENT", "evann"), ("PRICING", "evprc"), ("CLOSING", "evcls"), ("EXERCISE", "evexr"), ("EXPIRY", "evexp")) if g(prefix + fld)]
    if ch:                                                                           # R03-22 A01.04: distinct dated corporate events (typed dates, assumed unless evidenced)
        a["chronology"] = ch
    es = {}
    for part, fld in (("occurrence", "occref"), ("date", "dateref")):
        if g(prefix + fld):
            es[part] = {"basis": "SOURCE", "ref": _assoc(g(prefix + fld), aid)}
    if es:
        a["event_support"] = {"occurrence": es.get("occurrence") or {"basis": "ASSUMED"}, "date": es.get("date") or {"basis": "ASSUMED"}}
    elif srcs:
        a["event_support"] = {"occurrence": {"basis": "ASSUMED"}, "date": {"basis": "ASSUMED"}}


def _field(name, lab, val, lang, *, kind="text", ctx_opts=None):
    key = name.split("_")[-1]; sec = name.split("_")[1] if name.count("_") >= 3 else ""
    if key in ASSOC_SELECTS:
        o = '<option value="">—</option>' + "".join(f'<option value="{K.esc_exact(v)}"{" selected" if v == val else ""}>{e(lb)}</option>' for v, lb in (ctx_opts or []))
        if val and val not in [v for v, _ in (ctx_opts or [])]:
            o += f'<option value="{K.esc_exact(val)}" selected>{e(val)}</option>'
        return f'<label>{e(lab)}<select name="{e(name)}">{o}</select></label>'
    if key in ("ctxdetach", "ctxsrc"):
        return f'<label><input type="checkbox" name="{e(name)}" value="1"{" checked" if val else ""}> {e(lab)}</label>'
    if key in ("fuses", "nuses", "rtext"):
        return f'<label>{e(lab)}<input type="text" name="{e(name)}" value="{K.esc_exact(val)}"></label>'
    if key == "currency" and sec == "tr":
        return f'<label>{e(lab)}<input type="text" name="{e(name)}" value="{K.esc_exact(val)}"></label>'
    if key in ("rrule", "rbasis", "ibasis", "ftiming"):
        o = "".join(f'<option value="{K.esc_exact(v)}"{" selected" if v == val else ""}>{e(wd(v, lang) if v else "—")}</option>' for v in SELECTS[key])
        return f'<label>{e(lab)}<select name="{e(name)}">{o}</select></label>'
    opts = SELECTS.get(f"kind_{'fa' if sec == 'fa' else 'ac'}") if key == "kind" else SELECTS.get(key)
    if opts:
        o = "".join(f'<option value="{K.esc_exact(v)}"{" selected" if v == val else ""}>{e(wd(v, lang) if v else "—")}</option>' for v in opts)
        return f'<label>{e(lab)}<select name="{e(name)}">{o}</select></label>'
    im = ' inputmode="decimal"' if key in NUMERIC or name in ("fp_opening_shares",) else ""
    typ = "date" if key in ("date", "expiry", "maturity", "evann", "evprc", "evcls", "evexr", "evexp") or name in ("fp_asof", "fp_horizon") else "text"
    return f'<label>{e(lab)}<input type="{typ}" name="{e(name)}" value="{K.esc_exact(val)}"{im}></label>'


PREVIEW_PATH = "/project/funding/preview"                                     # R03-44 yi: POST target of the plan editor (preview, add row, back to edit)


def editor(lang, pid, f: dict, *, plan_id="", rev="", rows: dict | None = None, ctx_opts=None, csrf="") -> str:
    rows = rows or {}
    g = lambda k: f.get(k, "")
    basics = "".join([_field("fp_label", t("label", lang), g("fp_label"), lang),
                      f'<label>{e(t("unit", lang))}<select name="fp_unit">' + "".join(_unit_opt(u, u == (g("fp_unit") or "USD millions"), lang) for u in unit_options(g("fp_unit"))) + "</select></label>",
                      _field("fp_entity", t("entity", lang), g("fp_entity"), lang), _field("fp_share_class", t("share_class", lang), g("fp_share_class"), lang),
                      f'<label>{e(t("share_unit", lang))}<select name="fp_share_unit">' + "".join(_unit_opt(u, u == (g("fp_share_unit") or "millions of shares"), lang) for u in ("millions of shares", "shares")) + "</select></label>",
                      _field("fp_opening_shares", t("opening_shares", lang), g("fp_opening_shares"), lang), _field("fp_asof", t("asof", lang), g("fp_asof"), lang), _field("fp_horizon", t("horizon", lang), g("fp_horizon"), lang),
                      f'<label>{e(t("sameday", lang))}<select name="fp_sameday">' + "".join(f'<option value="{v}"{" selected" if v == (g("fp_sameday") or "UNKNOWN") else ""}>{e(wd(v, lang))}</option>' for v in ("UNKNOWN",) + F.ORDERS) + "</select></label>",
                      f'<label>{e(t("sameday_basis", lang))}<select name="fp_sameday_basis">' + "".join(f'<option value="{v}"{" selected" if v == (g("fp_sameday_basis") or "ASSUMPTION") else ""}>{e(wd(v, lang) if v != "SOURCE" else ("source" if lang != "fr" else "source"))}</option>' for v in ("ASSUMPTION", "SOURCE")) + "</select></label>",
                      _field("fp_omitted", t("omitted", lang), g("fp_omitted"), lang),
                      f'<label><input type="checkbox" name="fp_next_none" value="1"{" checked" if g("fp_next_none") else ""}> {e(t("next_none", lang))}</label>',
                      f'<label><input type="checkbox" name="fp_expected" value="1"{" checked" if g("fp_expected") else ""}> {e(t("expected", lang))}</label>',
                      V.hid("fp_fictional", g("fp_fictional")) if g("fp_fictional") else "",
                      f'<label>{e(t("precedence", lang))}<textarea name="fp_precedence" rows="3">{K.esc_exact(g("fp_precedence"))}</textarea></label>',
                      V.hid("fp_semantics", g("fp_semantics")) if g("fp_semantics") else "",
                      (f'<p class="mut" data-semantics="v1">{e(t("sem_v1", lang))}</p><label><input type="checkbox" name="fp_migrate" value="1"{" checked" if g("fp_migrate") else ""}> {e(t("migrate_opt", lang))}</label>' if g("fp_semantics") == F.SEMANTICS_V1 else ""),
                      (f'<p class="mut" data-precision="{F.PRECISION_LEGACY}">{e(t("prec_legacy", lang))}</p><label><input type="checkbox" name="fp_exact" value="1"{" checked" if g("fp_exact") else ""}> {e(t("exact_opt", lang))}</label>'
                       if g("fp_semantics") and g("fp_semantics") != F.SEMANTICS_V4 else f'<p class="mut" data-precision="{F.PRECISION_EXACT}">{e(t("prec_exact", lang))}</p>')])
    out = [f'<fieldset><legend>{e(t("basics", lang))}</legend><div class="grid">{basics}</div></fieldset>']
    for sec, fields in ROWS.items():
        have = _rows_in(f, sec); n_rows = max(int(rows.get(sec, 0) or 0), (max(have) if have else 0) + 1)
        body = []
        for n in range(1, n_rows + 1):
            body.append('<div class="row">' + "".join(_field(f"fp_{sec}_{n}_{fl}", f'{t(fl if fl not in ("ref",) else "ref", lang)} {n}', g(f"fp_{sec}_{n}_{fl}"), lang, ctx_opts=ctx_opts) for fl in fields if not (fl in ASSOC_SELECTS + ("ctxdetach", "ctxsrc") and not ctx_opts and not g(f"fp_{sec}_{n}_{fl if fl in ASSOC_SELECTS else 'ctx'}"))) + "</div>")
        out.append(f'<fieldset><legend>{e(t(SEC[sec], lang))}</legend>{"".join(body)}<button name="fp_add" value="{sec}" class="sec" formaction="{e(K.href(PREVIEW_PATH, lang, {}))}" formmethod="post">{e(t("add_row", lang))}</button></fieldset>')
    # R03-44 yi (order §20): the editor POSTs to PREVIEW_PATH, so typed financial values never enter the page address, the language link,
    # the browser history or the request log; the answered page re-shows them only inside forms (hidden fields / inputs).
    return (f'<form method="post" action="{e(K.href(PREVIEW_PATH, lang, {}))}">{V.hid("csrf", csrf)}{V.hid("pid", pid)}{V.hid("fpm", "preview")}{V.hid("fp_numlang", "fr" if lang == "fr" else "en")}{V.hid("plan", plan_id)}{V.hid("rev", rev)}<p class="mut">{e(t("num_rule", lang))}</p>'
            + "".join(out) + f'<p><button>{e(t("preview", lang))}</button> {V.a("/project/funding", lang, t("cancel", lang), pid=pid, plan=plan_id)}</p></form>')


# ---------------------------------------------------------------- result
def precision_html(lang, res) -> str:
    """R03-32 W01: which calculation contract produced this result (an exact result says so; a legacy one is disclosed as legacy)."""
    if res.get("precision") == F.PRECISION_EXACT:
        v41 = (" Cette version porte aussi des règles de lecture enregistrées (sémantique\u00a04.1)." if lang == "fr" else " This version also carries saved reading rules (semantics 4.1).") if res.get("semantics") == F.SEMANTICS_V4S else ""   # R03-49 wf
        return f'<p class="mut" data-precision="{F.PRECISION_EXACT}">{e(t("prec_exact", lang) + v41)}</p>'
    return f'<p class="mut" data-precision="{F.PRECISION_LEGACY}">{e(t("prec_legacy", lang))}</p>'


def legacy_hint_html(lang, plan) -> str:
    """R03-32 W01 (display only): for a recorded legacy plan, whether the exact calculation of the same inputs differs. Nothing is migrated."""
    if F.is_exact(plan):
        return ""
    try:
        tr = F.exact_transition(plan)
    except DeltaRefusal:
        return ""
    if not tr["differences"]:
        return f'<p class="mut" data-exact-differs="0">{e(t("trans_none", lang))}</p>'
    msg = (f"Le calcul exact des mêmes données diffère sur {len(tr['differences'])} valeur(s)" + (" et change un état de paiement" if tr["states_changed"] else "") + ". La version enregistrée est conservée\u00a0; pour une version exacte\u00a0: Modifier, cocher la case du contrat exact, prévisualiser (la comparaison avant/après s’affiche), enregistrer."
           if lang == "fr" else f"The exact calculation of the same inputs differs in {len(tr['differences'])} value(s)" + (" and changes a payment state" if tr["states_changed"] else "") + ". The recorded version is kept; for an exact version: Edit, tick the exact-contract box, Preview (the before/after comparison is shown), Save.")
    return f'<p class="chg" data-exact-differs="{len(tr["differences"])}" data-exact-states-changed="{int(tr["states_changed"])}">{e(msg)}</p>'


def transition_html(lang, old_res, new_res) -> str:
    """R03-32 W01: the explicit before/after of a recorded plan read under the exact contract (a preview; nothing is migrated)."""
    diffs = F.result_differences(old_res, new_res)
    st = lambda r_: (r_["state"], r_.get("obligation_states"))
    body = (K.table(t("trans_h", lang), [t("trans_item", lang), t("trans_field", lang), t("trans_old", lang), t("trans_new", lang)],
                    [[e(f'{d_["scenario"]} · {d_["item"]}'), e(d_["field"]), e(d_["recorded"] if d_["recorded"] is not None else "—"), e(d_["exact"] if d_["exact"] is not None else "—")] for d_ in diffs], numeric_from=9)
            if diffs else f'<p data-transition-none="1">{e(t("trans_none", lang))}</p>')
    return (f'<section data-transition="exact" data-transition-diffs="{len(diffs)}"><h3>{e(t("trans_h", lang))}</h3>' + (f'<p data-states-changed="1"><strong>{e(t("trans_states", lang))}</strong></p>' if st(old_res) != st(new_res) else "")
            + body + "</section>")


MIG_TXT = {   # R03-43 xf1 (IR43-S1-03): what an explicit legacy migration did not carry over as plan amounts, and why (EN/FR)
    "en": {"h": "Not carried over as plan amounts by the migration", "payment": "payment", "receipt": "receipt", "account": "account opening",
           "fx": "{item} ({kind}): {amount} {ccy} — kept in {ccy}; one currency per plan, nothing is converted, so it is not run. Restate it in {pccy} from a source with the rate and its quotation to include it.",
           "rate": " The calendar’s rate: {rate} ({conv}, {date}).",
           "CURRENCY_DIFFERS": "{item} ({kind}): the alternative is stated in {unit}, the plan in {punit}; nothing is converted, so it was not migrated.",
           "UNIT_DIFFERS": "{item} ({kind}): the alternative is stated in {unit}, the plan in {punit}; nothing is rescaled silently, so it was not migrated.",
           "UNIT_NOT_READABLE": "{item} ({kind}): the alternative’s money unit is not readable; it was not migrated.",
           "CALENDAR_TRANSFER": "{item} (transfer of {amount} from {frm} to {to}, {date}): not migrated — a plan transfer must state whether restrictions are kept or released; add it to the plan explicitly.",
           "RECURRING_ITEM": "{item} ({kind} of {amount}, {freq} from {date}, {count} times): not migrated — recurring items are not expanded; add each instance to the plan explicitly.",
           "transfer": "transfer", "monthly": "monthly", "quarterly": "quarterly",
           "preview_h": "What a migration of {cal} would not carry over (nothing is saved yet)", "preview_none": "{cal}: every item would be carried over.",
           "OTHER": "{item} ({kind}): not migrated — a redemption or conversion needs its instrument’s principal ledger and policies stated in the plan.",
           # R03-43 xf3 (IR43-S3-05)
           "SAME_DAY_ORDER": "Same-day order “{order}” stated by the calendar (source: {source}): not migrated — a plan’s stated order records no source text, and in a plan an order link that contradicts it is refused instead of overriding it on that day. The draft tests both same-day orders; state the order in the plan to use it.",
           "ITEM_ORDER": "{item} ({kind}, {date}) follows {after} in the calendar: not migrated — a calendar ‘after’ link reorders that day inside every tested order, a plan order link instead removes the same-day order it contradicts. Add it to the plan as an order link to use it.",
           "same_day_order": "same-day order", "first_PAYMENTS_FIRST": "payments first", "first_RECEIPTS_FIRST": "receipts first",
           "ans_changes": "The answer changes: the calendar answers {cal}; the migrated draft, as it would be saved, would answer {plan} ({items}). Nothing is saved yet.",
           "ans_na": "The migrated draft gives no answer ({why}), before or after saving: the same draft would be saved. The calendar answers {cal}. Resolve what is listed above to compare the two answers.",
           "HOLDS": "HOLDS (every payment paid in every order tested)", "FAILS": "FAILS (a payment unpaid in every order tested)", "DEPENDS_ON_SAME_DAY_ORDER": "DEPENDS ON THE SAME-DAY ORDER",
           "P_HOLDS": "every payment PAID", "P_DEPENDS": "a payment depends on the same-day order", "P_FAILS": "a payment not paid",
           # R03-43 xf4 (IR43-S4-02)
           "F_calendar": "Calendar field “{field}” ({values}): not migrated — {why}", "F_account": "Account field “{field}” of {ids} ({values}): not migrated — {why}",
           "F_item": "Item field “{field}” of {ids} ({values}): not migrated — {why}",
           "W_allocation_policy": "the calendar’s rule for which accounts pay which payment; the draft has no such rule (every account allowed for the payment’s use can pay it), so its answer can differ. State the restriction in the plan to keep it.",
           "W_status": "every migrated item is an assumption in the draft (origin ASSUMPTION); the calendar’s status is not kept.",
           "W_source": "the item’s source reference is not kept; the draft’s item is an assumption.",
           "W_restriction_basis": "the draft keeps the account’s allowed uses but not the basis of the restriction.",
           "W_other": "the draft has no field for it; nothing reads it after the migration.",
           "ans_pay": "Payment by payment: {rows}.", "ans_pay_row": "{id} calendar {cal}, draft {plan}", "sep": "; ",
           "ans_first": "First payment not paid: calendar {cal}, draft {plan}.", "none": "none",
           "PS_PAID": "PAID", "PS_NOT_PAID": "NOT PAID", "PS_ORDER_DEPENDENT": "depends on the same-day order", "PS_NOT_IN_DRAFT": "not in the draft",
           "PS_NOT_IN_CALENDAR": "not in the calendar", "PS_unpaid": " (unpaid {amt})", "or": " or ",
           # R03-43 xf5 (IR43-S5-03)
           "PS_PRIORITY": "depends on payment priority on that day", "PS_day_short": " (the day is short by {amt})", "PS_OPEN": "not determined by the draft ({code})",
           "first_priority": "depends on payment priority on {date} ({ids})", "first_open": "not determined ({id} {code})",
           # R03-43 xf5 (IR43-S5-05)
           "PS_DEP_ALLOCATION": "depends on the allocation tested", "PS_DEP_EITHER": "depends on the tested order or allocation",
           "P_DEP_ALLOCATION": "a payment depends on the allocation tested", "P_DEP_EITHER": "a payment depends on the tested order or allocation"},
    "fr": {"h": "Non repris comme montants du plan lors de la migration", "payment": "paiement", "receipt": "encaissement", "account": "solde d’ouverture du compte",
           "fx": "{item} ({kind}) : {amount} {ccy} — conservé en {ccy} ; une seule devise par plan, rien n’est converti, il n’est donc pas exécuté. Exprimez-le en {pccy} à partir d’une source indiquant le taux et son sens de cotation pour l’inclure.",
           "rate": " Taux du calendrier : {rate} ({conv}, {date}).",
           "CURRENCY_DIFFERS": "{item} ({kind}) : l’option est exprimée en {unit}, le plan en {punit} ; rien n’est converti, elle n’a donc pas été migrée.",
           "UNIT_DIFFERS": "{item} ({kind}) : l’option est exprimée en {unit}, le plan en {punit} ; rien n’est remis à l’échelle sans le dire, elle n’a donc pas été migrée.",
           "UNIT_NOT_READABLE": "{item} ({kind}) : l’unité monétaire de l’option n’est pas lisible ; elle n’a pas été migrée.",
           "CALENDAR_TRANSFER": "{item} (transfert de {amount} de {frm} vers {to}, {date}) : non migré — un transfert de plan doit indiquer si les restrictions sont conservées ou levées ; ajoutez-le explicitement au plan.",
           "RECURRING_ITEM": "{item} ({kind} de {amount}, {freq} à partir du {date}, {count} fois) : non migré — les éléments récurrents ne sont pas développés ; ajoutez explicitement chaque occurrence au plan.",
           "transfer": "transfert", "monthly": "mensuel", "quarterly": "trimestriel",
           "preview_h": "Ce qu’une migration de {cal} ne reprendrait pas (rien n’est encore enregistré)", "preview_none": "{cal} : tous les éléments seraient repris.",
           "OTHER": "{item} ({kind}) : non migré — un remboursement ou une conversion exige le registre du principal de l’instrument et ses règles, indiqués dans le plan.",
           # R03-43 xf3 (IR43-S3-05)
           "SAME_DAY_ORDER": "Ordre du même jour « {order} » indiqué par le calendrier (source : {source}) : non migré — l’ordre indiqué d’un plan n’enregistre aucun texte de source, et dans un plan un lien d’ordre qui le contredit est refusé au lieu de l’emporter ce jour-là. Le brouillon teste les deux ordres du même jour ; indiquez l’ordre dans le plan pour l’utiliser.",
           "ITEM_ORDER": "{item} ({kind}, {date}) suit {after} dans le calendrier : non migré — un lien « après » du calendrier réordonne ce jour-là dans chaque ordre testé, un lien d’ordre d’un plan retire plutôt l’ordre du même jour qu’il contredit. Ajoutez-le au plan comme lien d’ordre pour l’utiliser.",
           "same_day_order": "ordre du même jour", "first_PAYMENTS_FIRST": "paiements d’abord", "first_RECEIPTS_FIRST": "encaissements d’abord",
           "ans_changes": "La réponse change : le calendrier répond {cal} ; le brouillon migré, tel qu’il serait enregistré, répondrait {plan} ({items}). Rien n’est encore enregistré.",
           "ans_na": "Le brouillon migré ne donne aucune réponse ({why}), ni avant ni après l’enregistrement : c’est le même brouillon qui serait enregistré. Le calendrier répond {cal}. Réglez ce qui est indiqué ci-dessus pour comparer les deux réponses.",
           "HOLDS": "TIENT (chaque paiement réglé dans chaque ordre testé)", "FAILS": "ÉCHOUE (un paiement non réglé dans chaque ordre testé)", "DEPENDS_ON_SAME_DAY_ORDER": "DÉPEND DE L’ORDRE DU MÊME JOUR",
           "P_HOLDS": "chaque paiement RÉGLÉ", "P_DEPENDS": "un paiement dépend de l’ordre du même jour", "P_FAILS": "un paiement non réglé",
           # R03-43 xf4 (IR43-S4-02)
           "F_calendar": "Champ du calendrier « {field} » ({values}) : non migré — {why}", "F_account": "Champ de compte « {field} » de {ids} ({values}) : non migré — {why}",
           "F_item": "Champ d’élément « {field} » de {ids} ({values}) : non migré — {why}",
           "W_allocation_policy": "la règle du calendrier indiquant quels comptes paient quel paiement ; le brouillon n’a pas cette règle (tout compte autorisé pour l’usage du paiement peut le payer), sa réponse peut donc différer. Indiquez la restriction dans le plan pour la conserver.",
           "W_status": "chaque élément migré est une hypothèse dans le brouillon (origine ASSUMPTION) ; le statut du calendrier n’est pas conservé.",
           "W_source": "la référence de source de l’élément n’est pas conservée ; l’élément du brouillon est une hypothèse.",
           "W_restriction_basis": "le brouillon conserve les usages autorisés du compte, mais pas le fondement de la restriction.",
           "W_other": "le brouillon n’a pas de champ pour cela ; rien ne le lit après la migration.",
           "ans_pay": "Paiement par paiement : {rows}.", "ans_pay_row": "{id} calendrier {cal}, brouillon {plan}", "sep": " ; ",
           "ans_first": "Premier paiement non réglé : calendrier {cal}, brouillon {plan}.", "none": "aucun",
           "PS_PAID": "RÉGLÉ", "PS_NOT_PAID": "NON RÉGLÉ", "PS_ORDER_DEPENDENT": "dépend de l’ordre du même jour", "PS_NOT_IN_DRAFT": "absent du brouillon",
           "PS_NOT_IN_CALENDAR": "absent du calendrier", "PS_unpaid": " (non réglé : {amt})", "or": " ou ",
           # R03-43 xf5 (IR43-S5-03)
           "PS_PRIORITY": "dépend de la priorité des paiements ce jour-là", "PS_day_short": " (le jour est à court de {amt})", "PS_OPEN": "non déterminé par le brouillon ({code})",
           "first_priority": "dépend de la priorité des paiements le {date} ({ids})", "first_open": "non déterminé ({id} {code})",
           # R03-43 xf5 (IR43-S5-05)
           "PS_DEP_ALLOCATION": "dépend de l’affectation testée", "PS_DEP_EITHER": "dépend de l’ordre ou de l’affectation testés",
           "P_DEP_ALLOCATION": "un paiement dépend de l’affectation testée", "P_DEP_EITHER": "un paiement dépend de l’ordre ou de l’affectation testés"}}


# R03-48 lead (R0348-LEAD-UI-03, order s27 "no internal field names in visible text"): the migration note named the stored field
# ("restriction_basis", "allocation_policy") and showed stored codes (IMPLEMENTATION_LIMIT, DISCLOSED). The visible line now uses words; the
# technical name stays in the data-not-migrated-field attribute. Unknown fields keep their own name (it is the record's own key).
_FIELD_LABELS = {"restriction_basis": ("basis of the restriction", "fondement de la restriction"),
                 "allocation_policy": ("rule assigning accounts to payments", "règle d’affectation des comptes aux paiements"),
                 "status": ("status", "statut"), "source": ("source reference", "référence de source")}
_VALUE_LABELS = {"CONTRACT": ("contract", "contrat"), "SOURCE_DISCLOSED": ("disclosed by the source", "publié par la source"),
                 "SCENARIO_POLICY": ("scenario policy", "politique de scénario"),
                 "IMPLEMENTATION_LIMIT": ("model limit, not a source restriction", "limite du modèle, pas une restriction de la source"),
                 "DISCLOSED": ("disclosed", "publié"), "ASSUMED": ("assumed", "supposé"), "POLICY": ("policy", "politique")}


def _field_label(fld: str, lang: str) -> str:
    lb = _FIELD_LABELS.get(fld)
    return lb[lang == "fr"] if lb else fld


def _field_values(fld: str, values: list, lang: str, raw: str) -> str:
    if fld in ("restriction_basis", "status") and values and all(isinstance(v, str) and v in _VALUE_LABELS for v in values):
        s = ", ".join(_VALUE_LABELS[v][lang == "fr"] for v in values)
    else:
        s = raw
    return (s[:200] + "…") if len(s) > 200 else s or "—"


def migration_notes_html(lang, plan) -> str:
    """R03-43 xf1 (IR43-S1-03): the migration record's fx_not_converted and not_migrated rows, in words, on the plan's page (typed codes kept)."""
    mg = (plan or {}).get("migration") or {}
    if mg.get("from") != "yuclaw.financing/1" or not (mg.get("fx_not_converted") or mg.get("not_migrated") or mg.get("not_migrated_fields")):
        return ""
    T_ = MIG_TXT["fr" if lang == "fr" else "en"]; e = K.esc; li = []
    pccy = plan.get("currency") or ""; punit = plan.get("money_unit") or ""
    for x in mg.get("fx_not_converted") or []:
        k = x.get("kind") or "receipt"; f_ = x.get("fx") or {}
        s_ = T_["fx"].format(item=x.get("item"), kind=T_.get(k, k), amount=num(x.get("amount"), lang), ccy=x.get("currency"), pccy=pccy)
        if f_.get("rate"):
            s_ += T_["rate"].format(rate=num(f_["rate"], lang), conv=f_.get("convention") or "to_per_from", date=f_.get("rate_date") or "—")
        li.append(f'<li data-migration-fx="{e(str(x.get("item")))}">{e(s_)}</li>')
    for x in mg.get("not_migrated") or []:
        code = x.get("code") or "OTHER"; rc = x.get("recurrence") or {}
        li.append(f'<li data-not-migrated="{e(code)}" data-not-migrated-item="{e(str(x.get("id")))}">' + e(T_.get(code, T_["OTHER"]).format(
            item=x.get("id"), kind=T_.get(x.get("kind"), x.get("kind")), unit=x.get("money_unit"), punit=punit, amount=num(x.get("amount"), lang) if x.get("amount") is not None else "—",
            frm=x.get("from"), to=x.get("to"), date=x.get("date") or "—", freq=T_.get(rc.get("freq"), rc.get("freq")), count=rc.get("count"),
            order=T_.get(f'first_{x.get("order")}', x.get("order")), source=x.get("source"), after=", ".join(str(a) for a in x.get("after") or []))) + "</li>")
    for x in mg.get("not_migrated_fields") or []:                             # R03-43 xf4 (IR43-S4-02): every field not carried, named
        sc_ = x.get("scope") if x.get("scope") in ("calendar", "account", "item") else "item"; fld = str(x.get("field")); ids = ", ".join(str(i) for i in x.get("ids") or [])
        vals = ", ".join(v if isinstance(v, str) else json.dumps(v, ensure_ascii=False, sort_keys=True) for v in x.get("values") or [])
        li.append(f'<li data-not-migrated="FIELD_NOT_CARRIED" data-not-migrated-field="{e(sc_)}:{e(fld)}" data-not-migrated-ids="{e(ids)}">'
                  + e(T_[f"F_{sc_}"].format(field=_field_label(fld, lang), ids=ids or "—", values=_field_values(fld, x.get("values") or [], lang, vals), why=T_.get(f"W_{fld}", T_["W_other"]))) + "</li>")
    return f'<section data-migration-notes="{len(li)}"><h3>{e(T_["h"])}</h3><ul class=c>' + "".join(li) + "</ul></section>"


def migration_answer(cal_body: dict, plan: dict) -> dict:
    """R03-43 xf3 (IR43-S3-05): before saving, the calendar's own answer class and the class the migrated draft would compute (both run now,
    nothing saved). Classes: HOLDS (every payment paid in every tested order), FAILS, DEPENDS_ON_SAME_DAY_ORDER; the draft's class comes from its
    obligation states (all PAID / some ORDER_DEPENDENT / some other state). {calendar, draft, changes, items, payments, first} or {calendar, refused}.
    R03-43 xf4 (IR43-S4-02): `changes` compares the FULL per-payment outcome, not only the class: each payment's state (PAID / NOT_PAID /
    ORDER_DEPENDENT) and its unpaid amounts over the tested orders, and the first payment not paid. `payments` lists every payment whose outcome
    differs (a payment missing on one side is listed with state NOT_IN_DRAFT / NOT_IN_CALENDAR); `first` = {calendar, draft} first payment not paid."""
    from decimal import Decimal as _D
    from v9.delta import paycal as PC
    cb = {k: v for k, v in cal_body.items() if k not in ("project", "derived_from")}
    cal = PC.run(cb)["status"]
    try:
        res = F.run(plan)
    except DeltaRefusal as exc:
        return {"calendar": cal, "refused": exc.code}
    if res.get("state") != "COMPUTED":
        return {"calendar": cal, "refused": res.get("state")}
    from v9.delta import fcontrol as FC
    obs = FC.read_states(res, plan)                                                 # R03-44 yc (IR43-S6-03): a day paid in full in a tested order is not 'not paid'
    dep = sorted(k for k, v in obs.items() if v == "ORDER_DEPENDENT"); other = sorted(k for k, v in obs.items() if v not in ("PAID", "ORDER_DEPENDENT"))
    draft = "FAILS" if other else "DEPENDS_ON_SAME_DAY_ORDER" if dep else "HOLDS"
    co = PC.payment_outcomes(cb); cpay = {x["id"]: x for x in co["payments"]}
    unpaid, order_, sstates = {}, [], {}
    for sc in res.get("scenarios") or []:
        for o in (sc.get("outcomes") or {}).get("obligations") or []:
            if o.get("id") not in unpaid:
                order_.append(o.get("id"))
            unpaid.setdefault(o.get("id"), set()).add(_D(str(o.get("unpaid") or "0")))
            sstates.setdefault(o.get("id"), set()).add(o.get("state"))
    norm = lambda v: format(v.normalize(), "f") if v else "0"                  # noqa: E731
    dpay = {}
    for k in order_ + [k for k in obs if k not in unpaid]:
        stt = obs.get(k)
        if not _open_state(stt) and any(_open_state(s_) for s_ in sstates.get(k, ())):   # R03-43 lead (IR43-S6-02): open in ANY tested order -> no
            stt = next(s_ for s_ in sorted(sstates[k], key=str) if _open_state(s_))       # per-payment unpaid amount (the listed-order amounts are hidden)
        if _open_state(stt):                                                    # R03-43 xf5 (IR43-S5-03): the draft engine's own status; it states no
            day = next((g for g in res.get("same_day") or [] if k in (g.get("payments") or [])), None)       # per-payment unpaid amount
            # R03-43 lead (IR43-S6-01): the engine's same-day row comes from its first tested order only, so no day shortfall amount is stated
            dpay[k] = {"state": stt, "unpaid": [], **({"day": {"date": day.get("date"), "payments": list(day.get("payments") or [])}} if day else {})}
            continue
        dpay[k] = {"state": "PAID" if stt == "PAID" else "ORDER_DEPENDENT" if stt == "ORDER_DEPENDENT" else "NOT_PAID", "unpaid": sorted({norm(v) for v in unpaid.get(k, set())}, key=_D)}
        if stt == "ORDER_DEPENDENT":                                            # R03-43 xf5 (IR43-S5-05): what the tested results differ by
            dpay[k]["by"] = _depends_by(res.get("scenarios") or [], k)
    rows = []
    for k in list(cpay) + [k for k in dpay if k not in cpay]:
        c_ = {k_: cpay[k][k_] for k_ in ("state", "unpaid")} if k in cpay else {"state": "NOT_IN_CALENDAR", "unpaid": []}
        d_ = dpay.get(k) or {"state": "NOT_IN_DRAFT", "unpaid": []}
        if c_ != {k_: d_[k_] for k_ in ("state", "unpaid")}:
            rows.append({"id": k, "calendar": c_, "draft": d_})
    first = {"calendar": co["first_not_paid"], "draft": None}                   # R03-43 xf5 (IR43-S5-03): a payment whose state the draft leaves open
    for k, d_ in dpay.items():                                                   # is never named its first payment not paid: the open day is given
        if d_["state"] == "PAID":
            continue
        if _open_state(d_["state"]):
            first["draft_open"] = {"id": k, "state": d_["state"], **(d_.get("day") or {})}
        else:
            first["draft"] = k
        break
    return {"calendar": cal, "draft": draft, "changes": cal in ("HOLDS", "FAILS", "DEPENDS_ON_SAME_DAY_ORDER") and (cal != draft or bool(rows) or first["calendar"] != first["draft"] or "draft_open" in first),
            "items": [f"{k} {obs[k]}" for k in (other or dep)], "payments": rows, "first": first,
            "draft_depends_on": sorted({d_["by"] for d_ in dpay.values() if d_.get("by")})}


def _depends_by(scen: list, pid) -> str:
    """R03-43 xf5 (IR43-S5-05): SAME_DAY_ORDER when the payment's tested result changes only between same-day orders, ALLOCATION when it
    changes only between the two tested allocations (narrowest / widest eligible account first), otherwise ORDER_OR_ALLOCATION."""
    from decimal import Decimal as _D
    v = {}
    for sc in scen:
        o = next((x for x in (sc.get("outcomes") or {}).get("obligations") or [] if x.get("id") == pid), None)
        if o is not None:
            v[(sc.get("order"), sc.get("allocation"), sc.get("placement"))] = (o.get("state"), _D(str(o.get("unpaid") or "0")))
    by_order = any(a[1:] == b[1:] and a[0] != b[0] and v[a] != v[b] for a in v for b in v)
    by_alloc = any(a[0] == b[0] and a[2] == b[2] and a[1] != b[1] and v[a] != v[b] for a in v for b in v)
    return "SAME_DAY_ORDER" if by_order and not by_alloc else "ALLOCATION" if by_alloc and not by_order else "ORDER_OR_ALLOCATION"


def _open_state(st) -> bool:
    """R03-43 xf5 (IR43-S5-03): a draft obligation state that does not say whether THIS payment is paid (fplan's own ambiguous states,
    as fplan.compare hides their per-payment amounts); ORDER_DEPENDENT is shown with its tested amounts instead."""
    return st in ("DAY_SHORTFALL_PRIORITY_UNKNOWN", "NOT_DETERMINED_ELIGIBILITY_UNKNOWN") or str(st).startswith(("UNRESOLVED", "MODEL_INPUT_CONFLICT"))


def _pay_word(T_, x, lang) -> str:
    st = x["state"]
    if _open_state(st):                                                         # R03-43 xf5 (IR43-S5-03): never NOT PAID (unpaid 0)
        sh = (x.get("day") or {}).get("day_shortfall")
        if st == "DAY_SHORTFALL_PRIORITY_UNKNOWN":
            return T_["PS_PRIORITY"] + (T_["PS_day_short"].format(amt=num(sh, lang)) if sh is not None else "")   # sh is never set since IR43-S6-01
        return T_["PS_OPEN"].format(code=st)
    w_ = T_.get(f"PS_{st}", st) if st != "ORDER_DEPENDENT" else T_[{"ALLOCATION": "PS_DEP_ALLOCATION", "ORDER_OR_ALLOCATION": "PS_DEP_EITHER"}.get(x.get("by"), "PS_ORDER_DEPENDENT")]
    if st == "NOT_PAID" or (st == "ORDER_DEPENDENT" and any(u != "0" for u in x["unpaid"])):
        w_ += T_["PS_unpaid"].format(amt=(T_["or"]).join(num(u, lang) for u in x["unpaid"]))
    return w_


def _migration_answer_html(lang, cal_body, plan) -> str:
    T_ = MIG_TXT["fr" if lang == "fr" else "en"]
    try:
        a = migration_answer(cal_body, plan)
    except (DeltaRefusal, ValueError, KeyError, TypeError):
        return ""
    if "refused" in a:
        return f'<p class="una" role="note" data-migration-answer="NOT_COMPUTED">{K.esc(T_["ans_na"].format(why=a["refused"], cal=T_.get(a["calendar"], a["calendar"])))}</p>'
    if not a["changes"]:
        return ""
    by_ = a.get("draft_depends_on") or ["SAME_DAY_ORDER"]                        # R03-43 xf5 (IR43-S5-05): an allocation difference is said as one
    pl = {"HOLDS": T_["P_HOLDS"], "DEPENDS_ON_SAME_DAY_ORDER": T_["P_DEPENDS" if by_ == ["SAME_DAY_ORDER"] else "P_DEP_ALLOCATION" if by_ == ["ALLOCATION"] else "P_DEP_EITHER"], "FAILS": T_["P_FAILS"]}[a["draft"]]
    txt = T_["ans_changes"].format(cal=T_.get(a["calendar"], a["calendar"]), plan=pl, items=", ".join(a["items"]) or "—")
    if a.get("payments"):                                                      # R03-43 xf4 (IR43-S4-02): payment by payment
        txt += " " + T_["ans_pay"].format(rows=T_["sep"].join(T_["ans_pay_row"].format(id=x["id"], cal=_pay_word(T_, x["calendar"], lang), plan=_pay_word(T_, x["draft"], lang)) for x in a["payments"]))
    f_ = a.get("first") or {}
    if f_.get("calendar") != f_.get("draft") or f_.get("draft_open"):
        o_ = f_.get("draft_open")                                               # R03-43 xf5 (IR43-S5-03): an open day is said, never a payment named
        plan_first = (T_["first_priority"].format(date=o_.get("date"), ids=", ".join(o_.get("payments") or [o_["id"]])) if o_ and o_["state"] == "DAY_SHORTFALL_PRIORITY_UNKNOWN" and o_.get("date")
                      else T_["first_open"].format(id=o_["id"], code=o_["state"]) if o_ else f_.get("draft") or T_["none"])
        txt += " " + T_["ans_first"].format(cal=f_.get("calendar") or T_["none"], plan=plan_first)
    pays = " ".join(x["id"] for x in a.get("payments") or [])
    return (f'<p class="una" role="alert" data-migration-answer-changes="1" data-calendar-answer="{K.esc(a["calendar"])}" data-draft-answer="{K.esc(a["draft"])}" data-payments-differ="{K.esc(pays)}">'
            f'{K.esc(txt)}</p>')


def migration_preview_html(desk, lang, pid, cals, alts) -> str:
    """R03-43 xf1: before the explicit migration, per calendar of the project, what migrate_legacy would not carry over (the same function the
    save uses; nothing is saved here) and the calendar's own read-time notes (e.g. an opening account in another currency)."""
    from v9.delta import financing as FN, fxdisclose as FXD
    st = R.ResearchStore(desk.root); T_ = MIG_TXT["fr" if lang == "fr" else "en"]; out = []
    for m in cals:
        try:
            cal = st.history(m["id"])[-1]
            plan = F.migrate_legacy({k: v for k, v in cal["body"].items() if k not in ("project", "derived_from")}, [FN._alt_body(a) for a in alts])
        except (DeltaRefusal, ValueError, KeyError, TypeError) as exc:
            out.append(f'<p class="una" data-migration-preview-refused="{K.esc(m["id"])}">{K.esc(m.get("label") or m["id"])}{_frtypo.colon(lang)} {K.esc(refusal(exc, lang) if isinstance(exc, DeltaRefusal) else type(exc).__name__)}</p>'); continue
        name = f'{cal.get("name") or m["id"]} (v{cal["revision"]})'
        notes = migration_notes_html(lang, plan)
        body_ = notes.replace(f'<h3>{K.esc(T_["h"])}</h3>', "", 1) if notes else f'<p class="mut">{K.esc(T_["preview_none"].format(cal=name))}</p>'
        out.append(f'<div data-migration-preview="{K.esc(m["id"])}"><h3>{K.esc(T_["preview_h"].format(cal=name))}</h3>{body_}{_migration_answer_html(lang, cal["body"], plan)}{FXD.note_html(cal["body"], lang, name=name)}</div>')
    return "".join(out)


FT_T = {"en": {"h": "Facility amounts kept apart", "limit": "Facility limit", "limit_none": "not stated (the plan records the remaining availability only)",
               "committed": "Commitment", "CONFIRMED": "availability stated as confirmed", "NOT_CONFIRMED": "not confirmed: supplies no cash", "RULE_UNKNOWN": "availability rule unknown: supplies no cash",
               "start": "Available at the start", "drawn": "Drawn in this plan", "remaining": "Remaining availability after the plan", "proceeds": "Financing proceeds (gross)",
               "net": "Usable net proceeds (after fees, by permitted use)", "net_v": "{tot} in total: {parts}", "not_run": "Draws not run", "note": "A facility is not cash until a draw runs on its date under its stated rule; access is not guaranteed."},
        "fr": {"h": "Montants de la facilité distingués", "limit": "Plafond de la facilité", "limit_none": "non indiqué (le plan n’enregistre que la disponibilité restante)",
               "committed": "Engagement", "CONFIRMED": "disponibilité indiquée comme confirmée", "NOT_CONFIRMED": "non confirmée\u00a0: ne fournit aucune trésorerie", "RULE_UNKNOWN": "règle de disponibilité inconnue\u00a0: ne fournit aucune trésorerie",
               "start": "Disponible au début", "drawn": "Tiré dans ce plan", "remaining": "Disponibilité restante après le plan", "proceeds": "Produit du financement (brut)",
               "net": "Produit net utilisable (après frais, par usage permis)", "net_v": "{tot} au total\u00a0: {parts}", "not_run": "Tirages non exécutés", "note": "Une facilité n’est de la trésorerie qu’une fois un tirage exécuté à sa date selon sa règle indiquée\u00a0; l’accès n’est pas garanti."}}


def facility_terms_html(lang, terms: dict) -> str:
    if not terms:
        return ""
    x_ = FT_T["fr" if lang == "fr" else "en"]; sep = "\u00a0; " if lang == "fr" else "; "; co = "\u00a0: " if lang == "fr" else ": "
    keys = ("limit", "committed", "start", "drawn", "remaining", "proceeds", "net", "not_run"); ids = list(terms)
    val = {"limit": lambda f: num(f["limit"], lang) if f["limit"] is not None else e(x_["limit_none"]), "committed": lambda f: e(x_[f["committed"]]),
           "start": lambda f: num(f["available_start"], lang), "drawn": lambda f: num(f["drawn"], lang), "remaining": lambda f: num(f["remaining"], lang),
           "proceeds": lambda f: num(f["proceeds_gross"], lang),
           "net": lambda f: e(x_["net_v"].format(tot=num(f["usable_net_total"], lang), parts=sep.join(f"{k}{co}{num(v, lang)}" for k, v in f["usable_net"].items()) or "—")),
           "not_run": lambda f: e(", ".join(f["not_run"]) or "—")}
    rows = [[e(x_[k])] + [f'<span data-facility-term="{k}">{val[k](terms[i])}</span>' for i in ids] for k in keys]
    return f'<section data-facility-terms="1"><h3>{e(x_["h"])}</h3>' + K.table(x_["h"], [""] + ids, rows, numeric_from=9) + f'<p class="mut">{e(x_["note"])}</p></section>'


def result_html(lang, res, plan=None, *, desk=None) -> str:
    out = []
    from v9.delta import fcontrol as FC                                       # R03-42 wd: what decides this result (derived; nothing stored)
    ctl = FC.controlling(res, plan)
    c = FC.read_claim(res, ctl)                                               # R03-44 yc (XR-D02): a read-time reason withholds a recorded coverage statement
    if res["state"] == "INVALID":
        out.append(f'<section><h3>{e(t("problems", lang))}</h3><ul class=c>' + "".join(f'<li data-code="{e(p["code"])}">{e(wd(p["code"], lang))} — {e(p["action"])}<br><span class="mut">{e(p["detail"])}</span></li>' for p in res["problems"]) + "</ul></section>")
        out.append(FC.html(ctl, lang, esc=e, num=num, word=wd))
        return "".join(out) + tech(lang, f'<pre>{e(json.dumps({"state": res["state"], "result_digest": res["result_digest"], "problems": res["problems"]}, indent=1, ensure_ascii=False))}</pre>')
    out.append(precision_html(lang, res))
    if res.get("known_limits"):
        out.append(f'<section data-semantics="v1"><p class="mut">{e(t("sem_v1", lang))}</p><ul class=c>' + "".join(f"<li>{e(_v1_limit(x, lang))}</li>" for x in res["known_limits"]) + "</ul></section>")
    if res.get("conditional"):
        out.append(f'<section data-conditional="1"><h3>{e(t("cond_h", lang))}</h3><p>{e(wd("CONDITIONAL_EXAMPLE_NOT_A_COMPLETE_STATEMENT", lang))}{_frtypo.colon(lang)} ' + ", ".join(f"{e(k)} = {num(v, lang)}" for k, v in res["conditional"]["values"].items()) + "</p></section>")
    if res["state"] == "ORDERING_UNRESOLVED":
        out.append(f'<section class="claim" data-claim="NOT_SHOWN"><h3>{e(t("claim", lang))}</h3><p>{e(t("not_shown", lang))}</p><ul class=c><li data-reason="ORDERING_UNRESOLVED">{e(wd("ORDERING_UNRESOLVED", lang))}</li></ul></section>' + _order_html(lang, res))
        return "".join(out) + tech(lang, f'<pre>{e(json.dumps({"state": res["state"], "result_digest": res["result_digest"], "orders_excluded": res["orders_excluded"]}, indent=1, ensure_ascii=False))}</pre>')
    if c["state"] == "LISTED_OBLIGATIONS_COVERED_UNDER_UNSUPPORTED_ASSUMPTIONS":
        out.append(f'<section class="claim" data-claim="{e(c["state"])}"><h3>{e(t("claim", lang))}</h3><p><strong>{e(wd(c["state"], lang))}</strong></p><ul class=c>' + "".join(f'<li data-unsupported="1">{e(x)}</li>' for x in c["unsupported_assumptions"]) + "</ul></section>")
    elif c["state"] == "LISTED_OBLIGATIONS_COVERED":
        hz = res["scope"]["horizon_end"] or ("la dernière date listée" if lang == "fr" else "the last listed date")
        orders = ", ".join(wd(o, lang) for o in res["orders_tested"]); allocs = ", ".join(wd(a_, lang) for a_ in res["allocations_tested"])
        txt = (f"obligations listées couvertes jusqu’au {hz} selon les hypothèses testées (ordres testés\u00a0: {orders}\u00a0; affectations\u00a0: {allocs})" if lang == "fr"
               else f"listed obligations covered through {hz} under the tested assumptions (tested orders: {orders}; allocations: {allocs})")
        out.append(f'<section class="claim" data-claim="{e(c["state"])}"><h3>{e(t("claim", lang))}</h3><p><strong>{e(txt)}</strong></p></section>')
    else:
        rt_ = f'<p class="una" data-claim-recorded="{e(c["recorded_state"])}">{e(wd("claim_read_time", lang))}</p>' if c.get("recorded_state") and c["recorded_state"] != "NOT_SHOWN" else ""
        out.append(f'<section class="claim" data-claim="NOT_SHOWN"><h3>{e(t("claim", lang))}</h3><p>{e(t("not_shown", lang))}</p>{rt_}<ul class=c>' + "".join(_reason_li(r_, res, lang) for r_ in c["reasons"]) + "</ul></section>")
    out.append(FC.html(ctl, lang, esc=e, num=num, word=wd))
    acts_ = FC.next_actions(ctl, plan, lang)                                    # R03-43 xd: the next research action on the first screen (derived)
    if acts_:
        xn_ = FC.NEXT["fr" if lang == "fr" else "en"]; out.append(f'<section data-next-research-summary="{len(acts_)}"><h3>{e(xn_["h"])}</h3><ol class=c>' + "".join(f'<li data-next-research-item="{e(a_["code"])}">{e(a_["text"])}</li>' for a_ in acts_) + "</ol></section>")
    sc = res["scope"]
    lim = list(c.get("limits") or [])
    ah_ = F.after_horizon_settlements(plan, res) if plan is not None else []           # R03-44 yd (YD-FPLAN-HZ-01): read-time; result and digests unchanged
    if ah_:
        out.append(f'<p class="flash" role="status" data-after-horizon-settlement="{e(",".join(a_["item"] for a_ in ah_))}">' + e(" ".join(a_["text"]["fr" if lang == "fr" else "en"] for a_ in ah_)) + "</p>")
    out.append(f'<section><h3>{e(t("limits", lang))}</h3><ul class=c>' + "".join(f"<li>{e(_limit_text(x, lang))}</li>" for x in lim) + f'<li>{e(t("horizon", lang))}{_frtypo.colon(lang)} {e(sc["horizon_end"] or "—")} · {e(t("asof", lang))}{_frtypo.colon(lang)} {e(sc["opening_as_of"] or wd("UNKNOWN", lang))}</li>'
               + f'<li>{e("Next obligation after the horizon" if lang != "fr" else "Prochaine obligation après l horizon".replace(" l ", " l’"))}{_frtypo.colon(lang)} {e(wd((sc["next_known_obligation_beyond_horizon"] or {}).get("state") if isinstance(sc["next_known_obligation_beyond_horizon"], dict) else (sc["next_known_obligation_beyond_horizon"] or ("listed below" if lang != "fr" else "listée ci-dessous")), lang))}</li>'
               + "".join(f'<li>{e(wd("AFTER_HORIZON", lang))}{_frtypo.colon(lang)} {e(k["item"])} {e(k.get("date") or "")} {e(num(k.get("amount"), lang) if k.get("amount") else "")}</li>' for k in sc["listed_after_horizon"]) + f'<li>{e(LIMITS_TXT[lang if lang == "fr" else "en"])}</li></ul></section>')
    if res["fx_blocked"]:
        out.append(f'<section><h3>{e(t("fx", lang))}</h3><ul class=c>' + "".join(f'<li>{e(x["item"])}{_frtypo.colon(lang)} {e(num(x["amount"], lang))} {e(x["currency"])}</li>' for x in res["fx_blocked"]) + "</ul></section>")
    out.append(migration_notes_html(lang, plan))
    if res["blocked"]:
        out.append(f'<section><h3>{e(t("blocked", lang))}</h3><ul class=c>' + "".join(f'<li data-code="{e(b["code"])}">{e(b["action"])}{_frtypo.colon(lang)} {e(wd(b["code"], lang))}' + (f' — {e(b["exact_single_shares"])} {e("exact single shares" if lang != "fr" else "actions unitaires exactes")}' if b.get("exact_single_shares") else "") + "</li>" for b in res["blocked"]) + "</ul></section>")
    if res["kept_out"]:
        out.append(f'<section><h3>{e(t("kept", lang))}</h3><ul class=c>' + "".join(f'<li>{e(k["item"])}{_frtypo.colon(lang)} {e(wd(k["reason"], lang))}</li>' for k in res["kept_out"]) + "</ul></section>")
    sts = FC.read_states(res, plan); sts_rec = res["obligation_states"]                 # R03-44 yc (IR43-S6-03): the first-scenario same-day label read per scenario
    split = set(FC.split_payable(res, plan))                                           # R03-51 xf (XF-ALLOC-SPLIT-01): a split of the eligible cash pays it
    head = [t("id", lang), t("date", lang), t("due", lang)] + [f'{t("paid", lang)} / {t("unpaid", lang)} — {_scen_name(s_, lang)}' for s_ in res["scenarios"]] + [t("state", lang)]
    ids = [x["id"] for x in res["scenarios"][0]["outcomes"]["obligations"]] if res["scenarios"] else []
    rows = []
    for oid in ids:
        xs = [next(x for x in s_["outcomes"]["obligations"] if x["id"] == oid) for s_ in res["scenarios"]]
        alloc_only = sts.get(oid) == "ORDER_DEPENDENT" and (FC.depends_on(res, oid) == {"ALLOCATION"} or oid in split)   # R03-43 xd (R0343-XD-ALLOC-01): the order does not decide it
        rows.append([e(oid), e(xs[0]["date"]), num(xs[0]["due"], lang)] + [f'{num(x["paid"], lang)} / {num(x["unpaid"], lang)}' for x in xs]
                    + [f'<span data-state="{e(sts.get(oid))}"' + (f' data-state-recorded="{e(sts_rec.get(oid))}"' if sts_rec.get(oid) != sts.get(oid) else "") + (' data-depends="ALLOCATION">' + e(FC.W["fr" if lang == "fr" else "en"]["k_ALLOCATION_DEPENDENT"]) if alloc_only else f'>{e(wd(sts.get(oid), lang))}')
                       + (f' <span class="mut">({e(wd("state_read_scope", lang).format(rec=wd(sts_rec.get(oid), lang)))})</span>' if sts_rec.get(oid) != sts.get(oid) else "") + '</span>'])
    out.append(K.table(t("obl", lang), head, rows, numeric_from=2))
    s_rows = [[e(_scen_name(s_, lang)), num(s_["outcomes"]["end_cash"], lang), num(s_["outcomes"]["unpaid_total"], lang), num(s_["outcomes"]["arithmetic_balance"], lang), e(_frtypo.sep(lang).join(f'{k.split("|")[1]}{_frtypo.colon(lang)} {num(v, lang)}' for k, v in s_["outcomes"]["end_by_lot"].items()))] for s_ in res["scenarios"]]
    out.append(K.table(t("scen", lang), [t("scen", lang), t("end_cash", lang), t("unpaid_total", lang), t("arith", lang), t("cash_lot", lang)], s_rows, numeric_from=1))
    if res["same_day"]:
        out.append(f'<section><h3>{e(t("sameday_h", lang))}</h3><ul class=c>' + "".join(f'<li data-sameday="{e(g["which_payment_is_short"] if "which_payment_is_short" in g else "NONE")}">{e(g["date"])}{_frtypo.colon(lang)} {e(", ".join(g["payments"]))} — {e(t("due", lang))} {num(g["due"], lang)}, {e(t("day_short", lang))} {num(g["day_shortfall"], lang)}'
                                                                             + (f'. {e(t("which_unknown", lang))}' if g.get("which_payment_is_short") == "UNRESOLVED_PRIORITY_UNKNOWN" else (f'. {e(t("alloc_unc", lang))} ({g["tested"]} {e(t("tested", lang))}, {g["untested"]} {e(t("untested", lang))})' if g.get("which_payment_is_short") == "ALLOCATION_UNCERTAIN" else "")) + "</li>" for g in res["same_day"]) + "</ul></section>")
    out.append(_order_html(lang, res) + _interest_html(lang, res) + _xfer_html(lang, res) + _ctx_html(lang, res, desk=desk))
    s0 = res["scenarios"][0] if res["scenarios"] else None
    if s0 and s0["capacity"]:
        crow = [[e(fid), e(wd(f_["kind"], lang)), num(f_["start_available"], lang), num(f_["end_available"], lang), num(f_["end_outstanding"], lang), e(f_.get("expiry") or "—")] for fid, f_ in s0["capacity"].items()]
        out.append(K.table(t("cap", lang), [t("id", lang), t("kind", lang), f'{t("available", lang)} (start)' if lang != "fr" else "disponible (début)", t("available", lang), t("outstanding", lang), t("expiry", lang)], crow, numeric_from=2))
        out.append(facility_terms_html(lang, F.facility_terms(plan or {}, s0["capacity"])) if plan else "")     # R03-45 ze (order §15)
    if s0 and s0["principal"]:
        prow = []
        for iid, i in s0["principal"].items():
            for r_ in i["rows"]:
                prow.append([e(f'{iid} — {r_["action"]}'), e(r_.get("date") or ""), f'<span data-pstate="{e(r_["state"])}">{e(wd(r_["state"], lang))}</span>' + (f' ({e(t("hyp_split", lang))})' if r_.get("basis") == "HYPOTHETICAL_FIXED_SPLIT" else (f' ({e(t("src_split", lang))})' if r_.get("basis") == "SOURCE_STATED_FIXED_SPLIT" else "")), num(r_.get("retired"), lang), num(r_.get("outstanding_after"), lang), num(r_.get("new_shares"), lang)])
            if not i["rows"]:
                prow.append([e(iid), "", "", "", num(i["end_outstanding"], lang), ""])
        out.append(K.table(t("prin", lang), [t("id", lang), t("date", lang), t("state", lang), t("retired", lang), t("outstanding", lang), t("issued", lang)], prow, numeric_from=3))
    sh = res["shares"]; rd = ctl["share_reading"]
    if ctl["shares_not_determined"]:                                          # R0342-WD-01 / R03-43 xb: a blocked, unresolved or not-run share step is not "0 new shares"
        nd = "non déterminé" if lang == "fr" else "not determined"
        sh = dict(sh, issued=None, after=None); iss_txt = aft_txt = e(nd)
    else:
        iss_txt, aft_txt = num(sh["issued"], lang), num(sh["after"], lang)
    rs_attr = f' data-share-reasons="{e(",".join(str(x["code"]) + ":" + str(x["action"]) for x in rd["reasons"]))}"' if rd["reasons"] else ""
    out.append(f'<section data-share-reading="{e(rd["state"])}"{rs_attr}><h3>{e(t("shares", lang))}</h3>{FC.conversion_status_html(rd, lang, esc=e, num=num, word=wd)}<p data-shares-after="{e(sh["after"] or "")}"{" data-shares-not-determined=" + chr(34) + e(",".join(x["action"] for x in ctl["shares_not_determined"])) + chr(34) if ctl["shares_not_determined"] else ""}>{e(t("opening_shares", lang))}{_frtypo.colon(lang)} {num(sh["opening"], lang)} · {e(t("issued", lang))}{_frtypo.colon(lang)} {iss_txt} · {e(t("after", lang))}{_frtypo.colon(lang)} {aft_txt} ({e(sh["share_unit"])}, {e(sh["share_class"] or "—")})</p>'
               + ("<ul class=c>" + "".join(f'<li>{e(x["action"])}{_frtypo.colon(lang)} {e(wd(x["state"], lang))} {num(x.get("new_shares"), lang) if x.get("new_shares") else ""}</li>' for x in sh["events"]) + "</ul>" if sh["events"] else "") + "</section>")
    if s0:
        tr = [[e(r_["id"]), e(r_["date"]), e(r_["kind"]), num(r_["amount"], lang), num(r_.get("paid"), lang) if r_["kind"] == "payment" else "", num(r_.get("shortfall"), lang) if r_.get("shortfall") else "", num(r_["total_cash_after"], lang)] for r_ in s0["outcomes"]["rows"]]
        out.append(f'<details><summary>{e(t("trace", lang))}</summary>' + K.table(t("trace", lang), [t("id", lang), t("date", lang), t("kind", lang), t("amount", lang), t("paid", lang), t("unpaid", lang), t("end_cash", lang)], tr, numeric_from=3) + "</details>")
    out.append(f'<p class="mut">{e(t("no_rank", lang))}</p>')
    out.append(tech(lang, f'<pre style="white-space:pre-wrap">{e(json.dumps({"state": res["state"], "semantics": res["semantics"], "claim": res["claim"], "obligation_states": res["obligation_states"], "result_digest": res["result_digest"], "plan_digest": res["plan_digest"]}, indent=1, ensure_ascii=False))}</pre>'))
    return "".join(out)


def _scen_name(s_, lang):
    return f'{wd(s_["order"], lang)}, {wd(s_["allocation"], lang)}' + (f', {wd(s_["placement"], lang)}' if s_.get("placement") and "/TRANSFERS_" in s_["name"] else "")


def _v1_limit(x, lang):
    if lang != "fr":
        return x
    return {F.V1_KNOWN_LIMITS[0]: "Enregistré selon la sémantique/1 (R03-15)\u00a0: un ordre choisi le même jour qui contredit un ordre indiqué n’est pas détecté\u00a0; les ordres vers des identifiants inconnus ou entre dates différentes sont ignorés.",
            F.V1_KNOWN_LIMITS[1]: "Enregistré selon la sémantique/1 (R03-15)\u00a0: des intérêts indiqués séparément gardent leur montant après un retrait partiel du principal et sont supprimés après un retrait complet.",
            F.V1_KNOWN_LIMITS[2]: "Ce sont les règles enregistrées de cette version\u00a0; une nouvelle version selon la sémantique/2 est une option explicite."}.get(x, x)


def _order_html(lang, res) -> str:
    o = res.get("ordering")
    if not o:
        return ""
    out = [f'<section data-ordering="1"><h3>{e(t("ord_h", lang))}</h3>']
    for k, why in (res.get("orders_excluded") or {}).items():
        out.append(f'<p data-excluded="{e(k)}">{e(t("ord_excluded", lang))}{_frtypo.colon(lang)} {e(wd(k, lang))} — {e(why.replace("contradicts ", "contredit " if lang == "fr" else "contradicts ").replace(" after ", " après " if lang == "fr" else " after "))}</p>')
    if o.get("resolution"):
        rows = [[e(" ← ".join(r_["edge"])), e(", ".join(r_["later"]) or "—"), e(", ".join(r_["earlier"]) or "—"), f'<span data-edge-status="{e(r_["status"])}">{e(wd(r_["status"], lang))}</span>'] for r_ in o["resolution"]]
        out.append(K.table(t("ord_res", lang), [t("ord_h", lang), t("ord_applied", lang) + " (1)", t("ord_applied", lang) + " (2)", t("state", lang)], rows, numeric_from=9))
    for row in res.get("interleavings") or []:
        if row["edge_consistent"] > 1:
            out.append(f'<details open data-interleavings="{e(row["date"])}"><summary>{e(t("inter_h", lang))} — {e(row["date"])}{_frtypo.colon(lang)} {row["tested"]} {e(t("tested", lang))}, {row["untested_edge_consistent"]} {e(t("untested", lang))}</summary><p class="mut">{e(t("inter_lead", lang))}</p><ul class=c>'
                       + "".join(f'<li data-order="{e(",".join(x["order"]))}">{e(" → ".join(x["order"]))}{_frtypo.colon(lang)} ' + _frtypo.sep(lang).join(f'{e(k)} {e(t("paid", lang))} {num(v["paid"], lang)} / {e(t("unpaid", lang))} {num(v["unpaid"], lang)}' for k, v in x["per_payment"].items()) + f' · {e(t("end_cash", lang))} {num(x["end_cash"], lang)}</li>' for x in row["orders"]) + "</ul></details>")
    return "".join(out) + "</section>"


def _interest_html(lang, res) -> str:
    xs = [x for x in res.get("interest_scope") or [] if x["state"] != "UNAFFECTED"]
    if not xs:
        return ""
    rows = [[e(x["item"]), e(x["on"] or "—"), e(x["date"] or "—"), e(wd(x["basis"], lang)), f'<span data-iscope="{e(x["state"])}">{e(wd(x["state"], lang))}</span>'] for x in xs]
    return f'<section data-interest-scope="1"><h3>{e(t("iscope_h", lang))}</h3><p class="mut">{e(t("iscope_lead", lang))}</p>' + K.table(t("iscope_h", lang), [t("id", lang), t("on", lang), t("date", lang), t("ibasis", lang), t("state", lang)], rows, numeric_from=9) + "</section>"


def _xfer_html(lang, res) -> str:
    xs = res.get("transfers") or []
    if not xs:
        return ""
    s0 = (res.get("scenarios") or [{}])[0].get("outcomes") or {}; moved = {x["id"]: x for x in s0.get("transfers") or []}
    rows = [[e(x["id"]), e(x["date"]), e(f'{x["from"]} → {x["to"]}'), num(x["amount"], lang), f'<span data-release="{e(x["release_basis"])}">{e(wd(x["rule"], lang))}{(" — " + e(wd(x["release_basis"], lang))) if x["rule"] == "RELEASE" else ""}</span>',
             (f'<span data-xfer-unknown="{e(x["unknown_effect"])}">{e(wd(x["unknown_effect"], lang))}</span>' if x.get("unknown_effect") else num((moved.get(x["id"]) or {}).get("moved"), lang))] for x in xs]
    return f'<section data-transfers="1"><h3>{e(t("xfer_h", lang))}</h3>' + K.table(t("xfer_h", lang), [t("id", lang), t("date", lang), t("from", lang) + " → " + t("to", lang), t("amount", lang), t("rrule", lang), t("moved", lang)], rows, numeric_from=3) + "</section>"


def _ctx_link(desk, ref, lang) -> str:
    """R03-44 yi (order §19 journey D): an association version on a plan page links to its own page (the cited cell, its document and
    the field-by-field check) whenever its question and issuer are known; otherwise the plain id as before."""
    txt = e(f'{ref["id"]} v{ref["rev"]}')
    if desk is None:
        return txt
    try:
        b = R.ResearchStore(desk.root).get(ref["id"], int(ref["rev"]))["body"]
    except (DeltaRefusal, KeyError, TypeError, ValueError, OSError):
        return txt
    iss = cited_issuer(desk, b)
    if iss and (b.get("question") or {}).get("tid"):
        return _assoc_link(b, ref["id"], ref["rev"], iss, lang)
    c = b.get("citation") or {}; sha = c.get("sha256")                              # no question/issuer: the cited passage in its archived document
    if isinstance(sha, str) and len(sha) == 64:
        try:
            from v9.delta import source_view as SV, srcindex as SI
            doc = ((SI.load(desk.root) or {}).get("documents") or {}).get(sha) or {}
            url = next((x_.get("url") for x_ in doc.get("publication") or [] if x_.get("url")), None)
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            url = None
        if url:
            return (f'{txt} — <a data-ctx-source="{e(ref["id"])}@{e(ref["rev"])}" href="{e(SV.href(lang, url, c.get("quote"), None, sha=sha))}">'
                    f'{e("passage cité" if lang == "fr" else "cited passage")}</a>')
    return txt


def _ctx_html(lang, res, desk=None) -> str:
    xs = res.get("source_contexts") or []
    if not xs:
        return ""
    rows = [[e(x["item"]), (_ctx_link(desk, x["ref"], lang) if x.get("ref") else "—"), f'<span data-ctx-state="{e(x["state"])}">{e(wd(x["state"], lang))}</span>'] for x in xs]
    return f'<section data-contexts="1"><h3>{e(t("ctx_h", lang))}</h3>' + K.table(t("ctx_h", lang), [t("id", lang), t("assoc", lang), t("state", lang)], rows, numeric_from=9) + "</section>"


LIMITS_TXT = {"en": "No cure, default, acceleration, legal priority or interest on arrears is modelled. Two same-day orders are tested, not every legal priority. The list is the listed obligations only.",
              "fr": "Aucune régularisation, aucun défaut, aucune exigibilité anticipée, priorité juridique ni intérêt de retard n'est modélisé. Deux ordres le même jour sont testés, pas toutes les priorités juridiques. La liste ne comprend que les obligations listées."}


_ALLOC_BASIS = {"en": (("saved allocation rule (ASSUMPTION", "saved allocation rule (your assumption"), ("saved allocation rule (SOURCE", "saved allocation rule (stated by a source")),
                "fr": (("which eligible cash pays first is the saved allocation rule (ASSUMPTION", "la trésorerie admissible utilisée en premier suit la règle d’affectation enregistrée (votre hypothèse"),
                       ("which eligible cash pays first is the saved allocation rule (SOURCE", "la trésorerie admissible utilisée en premier suit la règle d’affectation enregistrée (indiquée par une source"),
                       ("as stated by the cited source", "telle qu’indiquée par la source citée"),
                       ("; the result holds only if the cash is applied that way", "\u00a0; le résultat ne vaut que si la trésorerie est affectée ainsi"))}


def _limit_text(x, lang):
    for a_, b_ in _ALLOC_BASIS["fr" if lang == "fr" else "en"]:                     # R03-49 wj (R0349-WJ-ALLOCFR-01): fplan-semantics/4.1 saved-rule limit, no code shown
        x = x.replace(a_, b_)
    if lang != "fr":
        return x
    return (x.replace("cash from", "la trésorerie du").replace(" to ", " au ").replace("is not modelled", "n’est pas modélisée").replace("omitted operating uses", "usages d’exploitation omis")
            .replace("the horizon ends before a known later obligation; this is not complete funding", "l’horizon se termine avant une obligation ultérieure connue\u00a0; ce n’est pas un financement complet").replace("obligations after the horizon were not checked", "les obligations après l’horizon n’ont pas été vérifiées")
            .replace("hypothetical release of restricted cash", "levée hypothétique de trésorerie restreinte").replace("an assumption, not a source fact", "une hypothèse, pas un fait source")
            .replace("results are for the tested named scenarios only; other edge-consistent orders exist on", "résultats des seuls scénarios nommés testés\u00a0; d’autres ordres compatibles avec les ordres indiqués existent le"))


# ---------------------------------------------------------------- pages
def _relocale(q: dict, lang: str) -> dict:
    """R03-44 yi (order §20/§22): typed amounts survive a language switch. The editor records the number rule its amounts were typed under
    (fp_numlang). When the page is answered in the other language, each amount that parses under its own rule is re-shown under the page's
    rule (the same exact decimal: 4321.77 <-> 4321,77, grouping dropped, nothing rounded); an amount that does not parse is left exactly as
    typed, so the usual refusal names it. Forms without fp_numlang (older addresses) are read under the page's rule, as before."""
    src = q1(q, "fp_numlang"); tgt = "fr" if lang == "fr" else "en"
    if src not in ("en", "fr") or src == tgt:
        return q
    out = dict(q)
    for k, v in q.items():
        if k.startswith("fp_") and (k.rsplit("_", 1)[-1] in NUMERIC or k == "fp_opening_shares"):
            raw = v[0] if isinstance(v, list) else v
            if isinstance(raw, str) and raw.strip():
                try:
                    out[k] = [_loc(F.parse_amount(raw.strip(), src), tgt)]
                except DeltaRefusal:
                    out[k] = [raw]
    out["fp_numlang"] = [tgt]
    return out


def _back_edit_form(lang, pid, plan_id, rev, editq, csrf) -> str:
    """R03-44 yi (order §20): 'back to edit' re-opens the editor with the typed entries by POST (never as a link address)."""
    body = V.hid("pid", pid) + V.hid("plan", plan_id) + V.hid("rev", rev) + V.hid("fpm", "edit") + "".join(V.hid(k, v) for k, v in editq.items() if v)
    return (f'<form method="post" action="{e(K.href(PREVIEW_PATH, lang, {}))}" data-back-edit="POST">{V.hid("csrf", csrf)}{body}'
            f'<button class="sec">{e(t("back_edit", lang))}</button></form>')


def _plan_of_project(st, pid, plan_id, rev):
    """R03-48 lead (R0348-WJ-R-PLAN-MISMATCH, order s27 "mismatched project IDs", "unknown versions"): a plan of another project, an
    unknown plan id or a revision that is not a number was ignored silently (the page listed this project's plans as if nothing was asked).
    It is now refused with FUNDING_PLAN (EN/FR, next action: choose a current plan of this project). A plan named without a project field
    is never shown as belonging to this project."""
    if not plan_id:
        if rev:
            raise DeltaRefusal("FUNDING_PLAN", f"a revision ({rev!r}) was given without a plan")
        return
    try:
        hist = st.history(plan_id)
    except Exception:                                                                 # noqa: BLE001 - an unknown id is a refusal, not a server error
        hist = []
    if not hist or hist[-1].get("kind") != "FUNDING_PLAN":
        raise DeltaRefusal("FUNDING_PLAN", f"no funding plan {plan_id!r} in this workspace")
    if hist[-1]["body"].get("project") != pid:
        raise DeltaRefusal("FUNDING_PLAN", f"funding plan {plan_id} belongs to another project, not {pid}")
    if rev and not (rev.isdecimal() and any(r_.get("revision") == int(rev) for r_ in hist)):
        raise DeltaRefusal("FUNDING_PLAN", f"funding plan {plan_id} has no revision {rev!r}")


def v_funding(desk, lang, q, csrf, flash=None):
    rec = V._pid(desk, q); pid = rec["id"]; mode = q1(q, "fpm"); plan_id = q1(q, "plan"); st = R.ResearchStore(desk.root)
    _plan_of_project(st, pid, plan_id, q1(q, "rev"))
    out = [f'<h1>{e(t("h", lang))}</h1><p>{e(t("lead", lang))}</p>', V._isolated_note(desk, lang), _nav(lang, pid, plan_id)]
    if mode in ("edit", "preview") or q1(q, "fp_add"):
        q = _relocale(q, lang)
    if q1(q, "fp_add") or mode == "edit":
        f = {k: (v[0] if isinstance(v, list) else v) for k, v in q.items() if k.startswith("fp_")}
        rows = {}
        if q1(q, "fp_add"):
            sec = q1(q, "fp_add"); have = _rows_in(f, sec); rows[sec] = (max(have) if have else 0) + 2
        if mode == "edit" and plan_id and not any(k.startswith("fp_") and k != "fp_add" for k in q):
            r_ = st.get(plan_id, int(q1(q, "rev")) if q1(q, "rev").isdecimal() else None); f = plan_to_form(F.plan_body(r_), lang)
        elif mode == "edit" and q1(q, "tpl") and not any(k.startswith("fp_") for k in q):
            f = plan_to_form(F.fixture(q1(q, "tpl")), lang)
        if q1(q, "stale_latest").isdecimal() and plan_id:                    # R03-43 xe (R0343-XE-STALE-01): a stale tab's entries stay below; the latest version is one click away
            out.append(stale_html(lang, pid, plan_id, q1(q, "rev"), q1(q, "stale_latest")))
        out.append(f'<section><h2>{e(t("edit", lang) if plan_id else t("new", lang))}</h2>' + editor(lang, pid, f, plan_id=plan_id, rev=q1(q, "rev"), rows=rows, ctx_opts=ctx_options(desk), csrf=csrf) + "</section>")
        return shell(lang, t("h", lang), "".join(out) + _back(lang, pid), q, flash=flash)
    if mode == "preview":
        try:
            plan = bind_contexts(desk, carry_base(desk, plan_from_form(q, lang), q)); F.validate(plan); F.ordering_check(plan)
        except DeltaRefusal as exc:
            q2 = dict(q); q2["fpm"] = ["edit"]
            return v_funding(desk, lang, q2, csrf, flash=refusal(exc, lang) + (" Vos saisies sont conservées ci-dessous." if lang == "fr" else " Your entries are kept below."))
        target = st.get(plan_id, int(q1(q, "rev"))) if plan_id and q1(q, "rev").isdecimal() else (st.history(plan_id)[-1] if plan_id else None)
        pv = F.preview(plan, target=target, context_states=_ctx(desk, plan))
        keep = "".join(V.hid(k, v[0] if isinstance(v, list) else v) for k, v in q.items() if k.startswith("fp_") and k != "fp_add" and (v[0] if isinstance(v, list) else v))
        save = f'<form method="post" action="{e(K.href("/project/funding/save", lang, {}))}">{V.hid("csrf", csrf)}{V.hid("pid", pid)}{V.hid("plan", plan_id)}{V.hid("rev", str(target["revision"]) if target else "")}{keep}{V.hid("token", pv["token"])}<button>{e(t("save", lang))}</button> {V.a("/project/funding", lang, t("cancel", lang), pid=pid, plan=plan_id)}</form>'
        editq = {k: (v[0] if isinstance(v, list) else v) for k, v in q.items() if k.startswith("fp_") and k != "fp_add"}
        trans = ""
        if plan.get("semantics") == F.SEMANTICS_V4 and (plan.get("migration") or {}).get("semantics_to") == F.SEMANTICS_V4 and (plan.get("migration") or {}).get("semantics_from") in F.SEMANTICS_ALL:
            leg = copy.deepcopy(plan); leg.pop("migration"); leg["semantics"] = plan["migration"]["semantics_from"]       # the same inputs read under the recorded semantics
            if leg["semantics"] == F.SEMANTICS_V1:
                leg["semantics"] = F.SEMANTICS
            try:
                trans = transition_html(lang, F.run(leg, context_states=_ctx(desk, leg)), pv["result"])
            except DeltaRefusal:
                trans = ""
        out.append(f'<section><h2>{e(t("prev_h", lang))}{_frtypo.colon(lang)} {e(plan["label"])}</h2>{save}{_back_edit_form(lang, pid, plan_id, q1(q, "rev"), editq, csrf)}{cited_html(desk, plan, lang)}{trans}{result_html(lang, pv["result"], plan, desk=desk)}</section>')
        return shell(lang, t("h", lang), "".join(out) + _back(lang, pid), q, flash=flash)
    if mode == "brief" and plan_id:
        r_ = st.get(plan_id, int(q1(q, "rev")) if q1(q, "rev").isdecimal() else None); res = F.run(F.plan_body(r_), context_states=_ctx(desk, F.plan_body(r_)))
        from v9.delta import fbrief as FB
        saved = FB.briefs_of(desk, plan_id, r_["revision"])
        later_b = FB.later_briefs_of(desk, plan_id)                                # R03-40 wc: named, not dropped
        sv = (f'<section class="noprint"><h2>{e(t("saved_briefs", lang))}</h2><ul class=c>' + "".join(f'<li data-brief="{e(b["id"])}" data-brief-replay="{e(FB.replay(desk, b)["state"])}">{e(b["name"])} — {e(t("reproduced", lang) if FB.replay(desk, b)["state"] == "REPRODUCED" else t("differs", lang))}</li>' for b in saved) + "</ul></section>") if saved else ""
        form = f'<form class="noprint" method="post" action="{e(K.href("/project/funding/brief/save", lang, {}))}">{V.hid("csrf", csrf)}{V.hid("pid", pid)}{V.hid("plan", plan_id)}{V.hid("rev", str(r_["revision"]))}<button>{e(t("save_brief", lang))}</button></form>'
        mu_ = F.plan_body(r_).get("money_unit") or ""                              # R03-31 W06 finding BRIEF-UNIT-01: the printable brief states the plan's unit
        unit_p = f'<p data-plan-unit="{e(mu_)}"><strong>{e("Montants en" if lang == "fr" else "Amounts in")} {e(mu_)}</strong> {e("(unité du plan ; rien n’est converti)" if lang == "fr" else "(the plan’s own unit; nothing is converted)")}</p>'
        if later_b:
            fr_ = lang == "fr"
            sv += (f'<section class="noprint" data-not-readable="{len(later_b)}"><h2>{e("Notes enregistrées que cette version ne peut pas ouvrir" if fr_ else "Saved briefs this version cannot open")}</h2><ul class=c>' + "".join(
                f'<li data-brief-state="UNSUPPORTED_VERSION" data-brief="{e(b["id"])}">' + e(f'{b["id"]} r{b["revision"]} ({b.get("name") or "—"}) — ' + (
                    f"enregistrée au format {b['body'].get('schema')}, une version plus récente que celle que cette version lit (yuclaw.funding-brief/1). Rien n’en a été rejoué ni calculé. Ouvrez-la avec la version de YUCLAW qui l’a enregistrée, ou une plus récente."
                    if fr_ else f"saved as {b['body'].get('schema')}, a later version than this build reads (yuclaw.funding-brief/1). Nothing was replayed or calculated from it. Open it with the version of YUCLAW that saved it, or a later one.")) + "</li>" for b in later_b) + "</ul></section>")
        body = f'<h1>{e(r_["name"])} (v{r_["revision"]})</h1><p>{e(t("lead", lang))}</p>' + unit_p + warnings_html(lang, F.plan_body(r_)) + derived_html(lang, F.plan_body(r_), res, desk=desk, pid=pid) + cited_html(desk, F.plan_body(r_), lang) + result_html(lang, res, F.plan_body(r_), desk=desk) + form + sv
        return shell(lang, r_["name"], body, q, printable=True)
    plans = _plans(desk, pid)
    if plans:
        from v9.delta.contracts import later_version
        def _row(r_):
            later_sem = later_version("fplan.semantics", r_["body"].get("semantics"))   # R03-43 xb: a plan saved under a later SEMANTIC version (e.g. a proposed /5)
            if later_version("funding-plan", r_["body"].get("schema")) or later_sem:  # R03-40 wc: one later plan no longer refuses the whole page:
                fr_ = lang == "fr"; sch = r_["body"].get("semantics") if later_sem else r_["body"].get("schema")   # it is named with its version; no claim is calculated from it
                rd_ = ", ".join(F.SEMANTICS_ALL) if later_sem else "yuclaw.funding-plan/1"
                msg = (f"enregistré au format {sch}, une version plus récente que celle que cette version lit ({rd_}). Aucun résultat n’en a été calculé. Ouvrez-le avec la version de YUCLAW qui l’a enregistré, ou une plus récente."
                       if fr_ else f"saved as {sch}, a later version than this build reads ({rd_}). No result was calculated from it. Open it with the version of YUCLAW that saved it, or a later one.")
                return [e(f'{r_["id"]} ({r_["name"]})'), e(f'v{r_["revision"]}'), f'<span data-plan-state="UNSUPPORTED_VERSION" data-plan="{e(r_["id"])}">{e(msg)}</span>', ""]
            res_ = F.run(F.plan_body(r_), context_states=_ctx(desk, F.plan_body(r_))); ah_ = F.after_horizon_settlements(F.plan_body(r_), res_)       # R03-44 yd (YD-FPLAN-HZ-01)
            return [V.a("/project/funding", lang, r_["name"], pid=pid, plan=r_["id"]), e(f'v{r_["revision"]}'), e(wd(res_["claim"]["state"], lang)) + (f' <span class="tag" data-after-horizon-settlement="{e(",".join(a_["item"] for a_ in ah_))}">{e("pas un financement complet" if lang == "fr" else "not complete funding")}</span>' if ah_ else ""), e(t("fictional", lang) if r_["body"].get("fictional") else "")]
        rows = [_row(r_) for r_ in sorted(plans, key=lambda r_: int(r_["id"].split("-")[1]))]
        out.append(K.table(t("plans", lang), [t("label", lang), t("versions", lang), t("claim", lang), ""], rows, numeric_from=9))
    else:
        out.append(f'<p>{e(t("none", lang))}</p>')
    if plan_id:
        r_ = st.get(plan_id, int(q1(q, "rev")) if q1(q, "rev").isdecimal() else None); res = F.run(F.plan_body(r_), context_states=_ctx(desk, F.plan_body(r_))); hist = st.history(plan_id)
        vers = "".join(f'<li>{V.a("/project/funding", lang, "v" + str(h["revision"]), pid=pid, plan=plan_id, rev=h["revision"])}{" ←" if h["revision"] == r_["revision"] else ""}</li>' for h in hist)
        out.append(f'<section data-plan="{e(plan_id)}" data-rev="{r_["revision"]}"><h2>{e(r_["name"])} (v{r_["revision"]})</h2><p>{V.a("/project/funding", lang, t("edit", lang), pid=pid, plan=plan_id, rev=r_["revision"], fpm="edit")} · '
                   f'{V.a("/project/funding", lang, t("brief", lang), pid=pid, plan=plan_id, rev=r_["revision"], fpm="brief")} · {V.a("/project/funding.json", lang, t("json", lang), pid=pid, plan=plan_id, rev=r_["revision"])} · {V.a("/project/funding/recovery", lang, t("recovery", lang), pid=pid, plan=plan_id)} · '
                   f'{V.a("/project/funding/inverse", lang, ti("h", lang), pid=pid, plan=plan_id)} · {V.a("/project/sensitivity", lang, "Sensibilité" if lang == "fr" else "Sensitivity", pid=pid, plan=plan_id)} · '
                   f'{_reading_links(lang, pid, plan_id)}</p>'
                   f'<h3>{e(t("versions", lang))}</h3><ul class=c>{vers}</ul>{warnings_html(lang, F.plan_body(r_))}{derived_html(lang, F.plan_body(r_), res, desk=desk, pid=pid)}{cited_html(desk, F.plan_body(r_), lang)}{legacy_hint_html(lang, F.plan_body(r_))}{result_html(lang, res, F.plan_body(r_), desk=desk)}{_allocation_control(lang, pid, plan_id, r_, res, q)}{_stated_rules(lang, pid, plan_id, r_, res, csrf, typed=({k: q1(q, k) for k in q if k.startswith(("al_", "sd_", "fx_"))} if flash else None))}{next_research_html(lang, pid, res, F.plan_body(r_), csrf)}</section>')
    tpl = "".join(f'<option value="{K.esc_exact(k)}">{e(k)} — {e(F.fixture(k)["label"].split(" — ")[-1])}</option>' for k in TEMPLATES)
    out.append(f'<section><h2>{e(t("new", lang))}</h2><p>{V.a("/project/funding", lang, t("blank", lang), pid=pid, fpm="edit")}</p>'
               + V.fm("/project/funding", lang, V.hid("pid", pid) + V.hid("fpm", "edit") + f'<label>{e(t("template", lang))}<select name="tpl">{tpl}</select></label>', csrf, button=t("start", lang), method="get") + "</section>")
    cals = [m for m in rec["body"]["members"] if m["kind"] == "SCHEDULE"]
    alts = [r_ for r_ in st.current("FINANCING") if r_["body"].get("project") == pid]
    if cals and alts:
        opts = "".join(f'<option value="{K.esc_exact(m["id"])}">{e(m.get("label") or m["id"])}</option>' for m in cals)
        out.append(f'<section><h2>{e(t("legacy", lang))}</h2>' + migration_preview_html(desk, lang, pid, cals, alts) + V.fm("/project/funding/migrate", lang, V.hid("pid", pid) + f'<label>{e(t("cal", lang))}<select name="sc">{opts}</select></label>', csrf, button=t("migrate", lang)) + "</section>")
    return shell(lang, t("h", lang), "".join(out) + _back(lang, pid), q, flash=flash)


def _allocation_control(lang, pid, plan_id, r_, res, q) -> str:
    """R03-48 wf (R0343-XD-ALLOC-02; owner choice ALLOCATION open): an explicit per-view statement of which eligible cash pays first (GET, not saved)."""
    from v9.delta import allocation as AL
    try:
        return AL.plan_control_html(lang, F.plan_body(r_), res, q, esc=e, num=num, href=K.href("/project/funding", lang, {}),
                                    hidden=V.hid("pid", pid) + V.hid("plan", plan_id) + V.hid("rev", str(r_["revision"])))
    except DeltaRefusal as exc:
        return f'<p class="flash" role="alert" data-allocation-refused="{e(exc.code)}">{e(refusal(exc, lang))}</p>'


def _stated_rules(lang, pid, plan_id, r_, res, csrf, typed=None) -> str:
    """R03-49 wf (ALLOCATION, SAMEDAY-PER-SCENARIO): the version's saved reading rules and the form that saves one as a NEW version."""
    from v9.delta import fstated_view as SV
    try:
        b = F.plan_body(r_)
        return SV.saved_html(lang, b, res) + SV.form_html(lang, pid, plan_id, r_["revision"], b, res, csrf, typed=typed)
    except DeltaRefusal as exc:
        return f'<p class="flash" role="alert" data-rules-refused="{e(exc.code)}">{e(refusal(exc, lang))}</p>'


def next_research_html(lang, pid, res, plan, csrf) -> str:
    """R03-43 xd: the saved plan's first screen names what to find next (from fcontrol) and offers the project's existing source-request form
    (POST /project/request/save) prefilled with it. Nothing here changes the plan or its result."""
    from v9.delta import context_view as CXV, fcontrol as FC
    acts = FC.next_actions(FC.controlling(res, plan), plan, lang); x = FC.NEXT["fr" if lang == "fr" else "en"]; tt = CXV.RQ_T["fr" if lang == "fr" else "en"]
    if not acts:
        return ""
    inp = lambda n, v: f'<label>{e(tt[n])}<input name="{n}" value="{K.esc_exact(v)}" maxlength="120" autocomplete="off"></label>'      # noqa: E731
    rows = []
    for a_ in acts:
        rows.append(f'<li data-next-research-item="{e(a_["code"])}">{e(a_["text"])}<form class="noprint" method="post" action="{e(K.href("/project/request/save", lang, {}))}">{V.hid("csrf", csrf)}{V.hid("pid", pid)}'
                    + inp("entity", plan.get("entity") or "") + inp("metric", a_["text"][:120]) + inp("period", a_["period"] or "—")
                    + f'<label>{e(tt["cls"])}<select name="source_class">' + "".join(f'<option value="{c}">{e(tt[c])}</option>' for c in CXV.SOURCE_CLASSES) + f'</select></label><button class="sec">{e(tt["save"])}</button></form></li>')
    return f'<section id="next-research" class="noprint" data-next-research="{len(acts)}"><h3>{e(x["req_h"])}</h3><p class="mut">{e(x["lead"])}</p><ol class=c>{"".join(rows)}</ol></section>'


def funding_json(desk, q):
    st = R.ResearchStore(desk.root); r_ = st.get(q1(q, "plan"), int(q1(q, "rev")) if q1(q, "rev").isdecimal() else None); b = F.plan_body(r_); res = F.run(b, context_states=_ctx(desk, b))
    doc = {"schema": "yuclaw.funding-plan-export/1", "record": {"id": r_["id"], "revision": r_["revision"], "kind": r_["kind"]}, "plan": b, "result": res, "projection": F.projection(b, res), "owner_acceptance": "PENDING",
           "statement": "draft research; the result's claim, scope and limits travel with it; nothing here is a decision"}
    from v9.delta import fcontrol as FC                                       # R03-43 xb (DC06e): the share count as the page reads it; result/projection unchanged
    doc["share_reading"] = FC.share_reading(res, b) | {"note": "result.shares carries the engine's recorded figures; when share_reading.state is UNDETERMINED they exclude a blocked, unresolved or not-run share step and are not a determined count"}
    return (json.dumps(doc, indent=1, ensure_ascii=False, default=str) + "\n").encode("utf-8"), "application/json", f'{r_["id"]}_v{r_["revision"]}.json'


# R03-43 xe (order §09): pinned versions on the comparison page, plain-language mismatch names and the amount-only view (fplan.amount_match)
CMPX = {"en": {"earlier": "earlier version", "pinned": "Versions compared", "obligation_set": "obligations (date, amount, use, entity or currency)", "currency": "currency", "money_unit": "money unit",
               "horizon_end": "horizon end", "entity": "entity", "share_class": "share class", "share_unit": "share unit",
               "am_h": "Same obligations, amounts changed", "am_lead": "Paired only through the recorded link between these two versions; each obligation keeps its id, date, use, entity and currency, and only its amount differs. Computed on this page, not saved; the comparison above, its result and its digest are unchanged.",
               "am_none_h": "Why no numeric difference is calculated", "am_none": "No difference is calculated between these columns because the obligations cannot be matched as the same obligations:",
               "REVISION_OF_SAME_PLAN": "a later revision of the same plan", "DERIVED_FROM": "made from the other version (recorded derivation)", "rel": "Recorded link",
               "obl": "Obligation", "first": "First plan", "this": "This plan", "delta": "Change", "due": "amount due", "paid": "paid", "unpaid": "unpaid", "end": "Cash at end of horizon", "unpaid_t": "Unpaid in total",
               "other": "Other inputs also changed, so the change in results is not due to the amounts alone", "amount_only": "Only obligation amounts changed.", "recorded": "Recorded change",
               "NO_RECORDED_RELATIONSHIP": "no recorded revision or derivation links these two versions; the same label in another plan is not the same obligation",
               "BASIS_DIFFERS": "the basis differs", "OBLIGATION_ADDED": "an obligation appears only in this plan", "OBLIGATION_REMOVED": "an obligation appears only in the first plan",
               "OBLIGATION_IDENTITY_CHANGED": "an obligation changed more than its amount", "OBLIGATION_ID_NOT_UNIQUE": "an obligation id is missing or repeated", "NOT_COMPUTED": "a plan has no computed result",
               "bad_pick": "This plan version is not in the project (it may have been opened in another tab); choose the plans again.",
               "f_amount": "amount", "f_date": "date", "f_use": "use", "f_entity": "entity", "f_currency": "currency", "f_unit": "unit", "f_kind": "kind", "f_pool": "account", "f_instrument": "instrument", "f_facility": "facility"},
        "fr": {"earlier": "version antérieure", "pinned": "Versions comparées", "obligation_set": "obligations (date, montant, emploi, entité ou devise)", "currency": "devise", "money_unit": "unité monétaire",
               "horizon_end": "fin d’horizon", "entity": "entité", "share_class": "catégorie d’actions", "share_unit": "unité d’actions",
               "am_h": "Mêmes obligations, montants modifiés", "am_lead": "Appariement uniquement par le lien enregistré entre ces deux versions\u00a0; chaque obligation garde son identifiant, sa date, son emploi, son entité et sa devise, et seul son montant diffère. Calculé sur cette page, non enregistré\u00a0; la comparaison ci-dessus, son résultat et son empreinte sont inchangés.",
               "am_none_h": "Pourquoi aucun écart chiffré n’est calculé", "am_none": "Aucun écart n’est calculé entre ces colonnes, car les obligations ne peuvent pas être appariées comme étant les mêmes\u00a0:",
               "REVISION_OF_SAME_PLAN": "une révision ultérieure du même plan", "DERIVED_FROM": "établie à partir de l’autre version (dérivation enregistrée)", "rel": "Lien enregistré",
               "obl": "Obligation", "first": "Premier plan", "this": "Ce plan", "delta": "Variation", "due": "montant dû", "paid": "payé", "unpaid": "impayé", "end": "Trésorerie en fin d’horizon", "unpaid_t": "Total impayé",
               "other": "D’autres données ont aussi changé\u00a0; la variation des résultats n’est donc pas due aux seuls montants", "amount_only": "Seuls les montants des obligations ont changé.", "recorded": "Modification enregistrée",
               "NO_RECORDED_RELATIONSHIP": "aucune révision ni dérivation enregistrée ne relie ces deux versions\u00a0; le même libellé dans un autre plan n’est pas la même obligation",
               "BASIS_DIFFERS": "la base diffère", "OBLIGATION_ADDED": "une obligation n’existe que dans ce plan", "OBLIGATION_REMOVED": "une obligation n’existe que dans le premier plan",
               "OBLIGATION_IDENTITY_CHANGED": "une obligation a changé au-delà de son montant", "OBLIGATION_ID_NOT_UNIQUE": "un identifiant d’obligation manque ou est répété", "NOT_COMPUTED": "un plan n’a pas de résultat calculé",
               "bad_pick": "Cette version de plan n’est pas dans le projet (elle a peut-être été ouverte dans un autre onglet)\u00a0; choisissez de nouveau les plans.",
               "f_amount": "montant", "f_date": "date", "f_use": "emploi", "f_entity": "entité", "f_currency": "devise", "f_unit": "unité", "f_kind": "type", "f_pool": "compte", "f_instrument": "instrument", "f_facility": "facilité"}}


def _cx(k, lang):
    return CMPX["fr" if lang == "fr" else "en"].get(k, k[2:] if k.startswith("f_") else k)


STALE = {"en": "Your entries below were made on version {old}; version {new} was saved since (in another tab or by another edit). Saving them would replace that version's changes, so nothing was saved and they are kept here to copy. ",
         "fr": "Vos saisies ci-dessous ont été faites sur la version {old}\u00a0; la version {new} a été enregistrée depuis (dans un autre onglet ou par une autre modification). Les enregistrer remplacerait les changements de cette version\u00a0: rien n’a été enregistré et elles restent ici pour être recopiées. "}
STALE_LINK = {"en": "Open version {new} to edit it", "fr": "Ouvrir la version {new} pour la modifier"}
STALE_CMP = {"en": "Compare version {old} with version {new}", "fr": "Comparer la version {old} et la version {new}"}


def stale_html(lang, pid, plan_id, old, new) -> str:
    L = "fr" if lang == "fr" else "en"; old = old if str(old).isdecimal() else "?"
    return (f'<section class="flash" role="alert" data-stale-target="{e(new)}"><p>{e(STALE[L].format(old=old, new=new))}'
            f'{V.a("/project/funding", lang, STALE_LINK[L].format(new=new), pid=pid, plan=plan_id, rev=new, fpm="edit")}'
            + (f' · <a href="{e(K.href("/project/funding/compare", lang, {"pid": pid}))}&amp;pl={e(plan_id)}%40{e(old)}&amp;pl={e(plan_id)}%40{e(new)}">{e(STALE_CMP[L].format(old=old, new=new))}</a>' if old != "?" else "")
            + "</p></section>")


def _picked(st, plans, chosen):
    """'FP-1' = the latest version; 'FP-1@2' = that exact version (pinned). Only plans of this project."""
    ids = {r_["id"] for r_ in plans}; out = []
    for x in chosen[:F.MAX_PLANS + 1]:
        i_, _, r_ = x.partition("@")
        if i_ not in ids or (r_ and not r_.isdecimal()):
            raise DeltaRefusal("FPLAN_PICK", f"{x}: not a plan version of this project")
        try:
            out.append(st.get(i_, int(r_)) if r_ else st.history(i_)[-1])
        except DeltaRefusal:
            raise DeltaRefusal("FPLAN_PICK", f"{x}: not a plan version of this project") from None
    return out


def _am_detail(r_, lang) -> str:
    if r_["code"] == "BASIS_DIFFERS":
        return ", ".join(_cx(x, lang) for x in r_["fields"])
    if r_["code"] == "OBLIGATION_IDENTITY_CHANGED":
        return f'{r_["obligation"]} — ' + _frtypo.sep(lang).join(f'{_cx("f_" + k, lang)} {v[0] if v[0] is not None else "—"} → {v[1] if v[1] is not None else "—"}' for k, v in sorted(r_["values"].items()))
    return str(r_.get("obligation") or r_.get("detail") or "")


def amount_match_html(lang, recs, am) -> str:
    """R03-43 xe: the amount-only view (MATCHED) or the named reasons (NOT_MATCHED) for every column after the first."""
    fr_ = lang == "fr"; sep = "\u00a0: " if fr_ else ": "; out = []
    for m in am:
        if m["state"] == "NOT_NEEDED":
            continue
        if m["state"] == "NOT_MATCHED":
            li = "".join(f'<li data-am-reason="{e(r_["code"])}">{e(_cx(r_["code"], lang))}' + (f'{sep}{e(_am_detail(r_, lang))}' if r_["code"] not in ("NO_RECORDED_RELATIONSHIP",) and r_.get("detail") else "") + "</li>" for r_ in m["reasons"])
            out.append(f'<section data-amount-match="NOT_MATCHED" data-am-plan="{e(m["plan"])}"><h2>{e(_cx("am_none_h", lang))} — {e(m["first"])} / {e(m["plan"])}</h2><p>{e(_cx("am_none", lang))}</p><ul class="c">{li}</ul></section>'); continue
        dd = m["differences"]; rows = []
        for a in m["amount_changes"]:
            po = dd["per_obligation"].get(a["obligation"]) or {}
            rows.append([e(a["obligation"]), num(a["first"], lang), num(a["this"], lang), f'<span data-am-delta="{e(a["obligation"])}|due|{e(a["delta"])}">{num(a["delta"], lang)}</span>',
                         f'<span data-am-delta="{e(a["obligation"])}|paid|{e(str(po.get("paid")))}">{num(po.get("paid"), lang)}</span>', f'<span data-am-delta="{e(a["obligation"])}|unpaid|{e(str(po.get("unpaid")))}">{num(po.get("unpaid"), lang)}</span>'])
        tot = [[e(_cx("end", lang)), num(dd["end_cash"][0], lang), num(dd["end_cash"][1], lang), f'<span data-am-delta="end_cash|{e(str(dd["end_cash"][2]))}">{num(dd["end_cash"][2], lang)}</span>', "", ""],
               [e(_cx("unpaid_t", lang)), num(dd["unpaid_total"][0], lang), num(dd["unpaid_total"][1], lang), f'<span data-am-delta="unpaid_total|{e(str(dd["unpaid_total"][2]))}">{num(dd["unpaid_total"][2], lang)}</span>', "", ""]]
        head = [_cx("obl", lang), f'{_cx("first", lang)} ({m["first"]})', f'{_cx("this", lang)} ({m["plan"]})', f'{_cx("delta", lang)} — {_cx("due", lang)}', f'{_cx("delta", lang)} — {_cx("paid", lang)}', f'{_cx("delta", lang)} — {_cx("unpaid", lang)}']
        rc = "".join(f'<li data-am-recorded="{e(str(c_.get("item")))}">{e(_cx("recorded", lang))}{sep}{e(str(c_.get("item")))} {e(_cx("f_" + str(c_.get("field")), lang))} {num(c_.get("old"), lang)} → {num(c_.get("new"), lang)}' + (f' ({e(str(c_.get("from_context")))} → {e(str((c_.get("to_context") or {}).get("id")))}@{e(str((c_.get("to_context") or {}).get("rev")))})' if c_.get("from_context") else "") + "</li>" for c_ in (m.get("recorded_changes") or []))
        note = f'<p data-am-amount-only="1">{e(_cx("amount_only", lang))}</p>' if m["amount_only"] else f'<p class="una" data-am-other="{e(",".join(m["other_inputs_changed"]))}">{e(_cx("other", lang))}{sep}{e(", ".join(m["other_inputs_changed"]))}.</p>'
        out.append(f'<section data-amount-match="MATCHED" data-am-plan="{e(m["plan"])}"><h2>{e(_cx("am_h", lang))} — {e(m["first"])} / {e(m["plan"])}</h2><p>{e(_cx("am_lead", lang))}</p>'
                   f'<p data-am-relationship="{e(m["relationship"])}">{e(_cx("rel", lang))}{sep}{e(m["plan"])} — {e(_cx(m["relationship"], lang))}</p>{note}' + (f'<ul class="c">{rc}</ul>' if rc else "")
                   + K.table(_cx("am_h", lang), head, rows + tot, numeric_from=1) + "</section>")
    return "".join(out)


_CONV_SHORT = {"en": {"NO_CONVERSION_REQUESTED": "no conversion requested", "ZERO_ISSUED": "zero shares issued", "CONVERSION_BLOCKED": "conversion blocked", "SHARE_COUNT_UNKNOWN": "share count unknown", "SUPPORTED_CONVERSION": "supported conversion",
                      "CONVERSION_TERMS_MISSING": "conversion terms missing", "SHARES_UNRESOLVED": "shares unresolved"},   # R03-45 ze (order §16)
               "fr": {"NO_CONVERSION_REQUESTED": "aucune conversion demandée", "ZERO_ISSUED": "aucune action émise", "CONVERSION_BLOCKED": "conversion bloquée", "SHARE_COUNT_UNKNOWN": "nombre d’actions inconnu", "SUPPORTED_CONVERSION": "conversion prise en charge",
                      "CONVERSION_TERMS_MISSING": "modalités de conversion manquantes", "SHARES_UNRESOLVED": "actions non résolues"}}   # R03-44 ye; R03-45 ze


def v_compare(desk, lang, q, csrf, flash=None):
    rec = V._pid(desk, q); pid = rec["id"]; st = R.ResearchStore(desk.root); plans = _plans(desk, pid)
    chosen = [x for x in q1(q, "plans").split(",") if x] or [v for k, vs in q.items() if k == "pl" for v in (vs if isinstance(vs, list) else [vs])]
    out = [f'<h1>{e(t("compare", lang))}</h1><p>{e(t("compare_lead", lang))}</p>', _nav(lang, pid)]
    kk = lambda r_: f'{r_["id"]}@{r_["revision"]}'  # noqa: E731
    boxes = "".join(f'<label><input type="checkbox" name="pl" value="{K.esc_exact(r_["id"])}"{" checked" if r_["id"] in chosen else ""}> {e(r_["name"])} (v{r_["revision"]})</label><br>'
                    + "".join(f'<label class="mut" style="margin-left:1.5em"><input type="checkbox" name="pl" value="{K.esc_exact(kk(h_))}"{" checked" if kk(h_) in chosen else ""}> {e(_cx("earlier", lang))} v{h_["revision"]}</label><br>' for h_ in st.history(r_["id"])[:-1])
                    for r_ in plans)
    out.append(V.fm("/project/funding/compare", lang, V.hid("pid", pid) + boxes, csrf, button=t("compare_btn", lang), method="get"))
    if chosen:
        try:
            recs = _picked(st, plans, chosen)
            cmp = F.compare([F.plan_body(r_) for r_ in recs])
            am = F.amount_match(recs, cmp) if len(recs) > 1 else []
        except DeltaRefusal as exc:
            msg = _cx("bad_pick", lang) if exc.code == "FPLAN_PICK" else refusal(exc, lang)
            out.append(f'<p class="flash" role="alert" data-refusal="{e(exc.code)}">{e(msg)}</p>'); return shell(lang, t("compare", lang), "".join(out) + _back(lang, pid), q, flash=flash)
        cols = cmp["columns"]; ids = sorted({oid for c in cols for oid in (c.get("per_obligation") or {})})
        from v9.delta import fcontrol as FC                                   # R0342-WD-01: a column whose plan has a blocked conversion has no determined share count
        rds_ = [FC.share_reading(F.run(F.plan_body(r_)), F.plan_body(r_)) if c.get("state") not in ("INVALID", "ORDERING_UNRESOLVED") else None for c, r_ in zip(cols, recs)]
        nd_ = [rd_ is not None and rd_["state"] == "UNDETERMINED" for rd_ in rds_]   # R03-43 xb: the same reading as the page
        ndt = e("non déterminé" if lang == "fr" else "not determined")
        shv = lambda c, i, k: f'<span data-shares-not-determined="1">{ndt}</span>' if nd_[i] else num(c.get(k), lang)  # noqa: E731
        head = [t("id", lang)] + [f'{r_["name"]} (v{r_["revision"]})' for r_ in recs]
        out.append(f'<p class="mut" data-compared="{e(",".join(kk(r_) for r_ in recs))}">{e(_cx("pinned", lang))}{chr(160) if lang == "fr" else ""}: ' + ", ".join(e(kk(r_)) for r_ in recs) + "</p>")
        rows = [[e(oid)] + [(f'{num(c["per_obligation"][oid]["paid"], lang)} / {num(c["per_obligation"][oid]["unpaid"], lang)} — {e(wd(c["per_obligation"][oid]["state"], lang))}' if oid in (c.get("per_obligation") or {}) else "—") for c in cols] for oid in ids]
        rows += [[e(t("end_cash", lang))] + [num(c.get("end_cash"), lang) for c in cols], [e(t("unpaid_total", lang))] + [num(c.get("unpaid_total"), lang) for c in cols], [e(t("issued", lang))] + [shv(c, i, "shares_issued") for i, c in enumerate(cols)], [e(t("after", lang))] + [shv(c, i, "shares_after") for i, c in enumerate(cols)],
                 [e(t("claim", lang))] + [e(wd(c["claim"]["state"], lang)) for c in cols]]
        from v9.delta import fstated_view as SV                               # R03-49 wf: the saved allocation / same-day reading of each compared version
        rows.append([e(SV.cmp_label(lang))] + [SV.compare_cell(lang, c) for c in cols])
        cw_ = FC.CONV_W["fr" if lang == "fr" else "en"]                       # R03-44 ye: the conversion status of every compared plan (derived)
        rows.append([e(cw_["h"])] + [(f'<span data-conversion-status="{e(rd_["conversion_status"])}" data-conversion-case="{e(rd_.get("conversion_case") or rd_["conversion_status"])}">{e(_CONV_SHORT["fr" if lang == "fr" else "en"][rd_.get("conversion_case") or rd_["conversion_status"]])}</span>' if rd_ else "—") for rd_ in rds_])
        if any(c.get("fx") for c in cols):                                    # R03-49 wx: each column's rates, or why its amounts are withheld
            from v9.delta import fxsurface as _FXS
            rows.append([e("Taux de change" if lang == "fr" else "Exchange rates")] + [(f'<span data-fx-col="{e(c["fx"]["state"])}">{e(_FXS.short(c["fx"], lang))}</span>' if c.get("fx") else "—") for c in cols])
        out.append(K.table(t("compare", lang), head, rows, numeric_from=1))
        from v9.delta import fterms_view as _FTV                              # R03-49 wd: saved financing terms read on each compared version
        out.append(_FTV.compare_terms_html(desk, recs, lang))
        if cmp["comparable"]:
            d_rows = [[e(d["label"] or "")] + [(f'<span data-shares-not-determined="1">{ndt}</span>' if k.startswith("shares") and (nd_[0] or nd_[n + 1]) else num(d[k], lang)) for k in ("end_cash", "unpaid_total", "shares_issued", "shares_after")] for n, d in enumerate(cmp["differences_vs_first"])]
            out.append(K.table(t("diff", lang), [t("label", lang), t("end_cash", lang), t("unpaid_total", lang), t("issued", lang), t("after", lang)], d_rows, numeric_from=1))
        else:
            out.append(f'<p data-comparable="false">{e(t("mismatch", lang))}{chr(160) if lang == "fr" else ""}: ' + _frtypo.sep(lang).join(e(f'{cols[m["plan"]]["label"]}{chr(160) if lang == "fr" else ""}: {", ".join(_cx(x, lang) for x in m["differs"])}') for m in cmp["mismatch"]) + "</p>")
            out.append(amount_match_html(lang, recs, am))
        out.append(f'<p class="mut">{e(t("no_rank", lang))}</p>' + tech(lang, f'<pre>{e(json.dumps({"comparable": cmp["comparable"], "mismatch": cmp["mismatch"], "result_digest": cmp["result_digest"], "amount_match": am}, indent=1, ensure_ascii=False))}</pre>'))
    return shell(lang, t("compare", lang), "".join(out) + _back(lang, pid), q, flash=flash)


RK_T = {"en": {"h": "What kind of answer this is", "fewest": "Smallest number of tested changes", "fewest_v": "{k} option(s): {sets}",
               "incl": "Inclusion-minimal recoveries", "incl_v": "{sets} (every smaller set was tested and does not meet the target)",
               "cost": "Lowest tested cost", "cost_v": "not compared: the listed options carry no declared cost",
               "best": "Best tested improvement", "best_v": "not compared: the search stops at the smallest size that meets the target; larger sets are not evaluated",
               "scope": "Scope of the search", "MINIMUM_COUNT_ESTABLISHED": "Established within the listed options: all {fewer} set(s) with fewer options were tested and none meets the target ({tested} of {total} sets tested). Not a global optimum: options that are not listed were not tested.",
               "EXHAUSTIVE_NONE_MEETS": "Exhaustive within the listed options: all {total} sets were tested and none meets the target.",
               "SEARCH_INCOMPLETE": "Search incomplete: {tested} of {total} sets tested; no smallest set and no impossibility is claimed.", "none": "none"},
        "fr": {"h": "Nature de cette réponse", "fewest": "Plus petit nombre de changements testés", "fewest_v": "{k} option(s)\u00a0: {sets}",
               "incl": "Rétablissements minimaux par inclusion", "incl_v": "{sets} (chaque ensemble plus petit a été testé et n’atteint pas la cible)",
               "cost": "Plus faible coût testé", "cost_v": "non comparé\u00a0: les options listées n’ont pas de coût déclaré",
               "best": "Meilleure amélioration testée", "best_v": "non comparé\u00a0: la recherche s’arrête à la plus petite taille qui atteint la cible\u00a0; les ensembles plus grands ne sont pas évalués",
               "scope": "Portée de la recherche", "MINIMUM_COUNT_ESTABLISHED": "Établi parmi les options listées\u00a0: les {fewer} ensemble(s) comptant moins d’options ont tous été testés et aucun n’atteint la cible ({tested} ensembles testés sur {total}). Pas un optimum global\u00a0: les options non listées n’ont pas été testées.",
               "EXHAUSTIVE_NONE_MEETS": "Exhaustive parmi les options listées\u00a0: les {total} ensembles ont tous été testés et aucun n’atteint la cible.",
               "SEARCH_INCOMPLETE": "Recherche incomplète\u00a0: {tested} ensembles testés sur {total}\u00a0; aucun plus petit ensemble ni aucune impossibilité n’est affirmé.", "none": "aucun"}}


def recovery_kinds_html(rc: dict, lang: str) -> str:
    """R03-45 ze (order §19): fplan.recovery_answer_kinds in words (derived; nothing saved)."""
    x_ = RK_T["fr" if lang == "fr" else "en"]; ak = F.recovery_answer_kinds(rc)
    js = lambda ms: " | ".join(", ".join(m) for m in ms) or x_["none"]       # noqa: E731
    fc = ak["fewest_changes"]
    rows = [("FEWEST_CHANGES", x_["fewest"], x_["fewest_v"].format(k=fc["size"], sets=js(fc["sets"])) if fc else x_["none"]),
            ("INCLUSION_MINIMAL", x_["incl"], x_["incl_v"].format(sets=js(ak["inclusion_minimal"])) if ak["inclusion_minimal"] else x_["none"]),
            ("LOWEST_TESTED_COST", x_["cost"], x_["cost_v"]), ("BEST_TESTED_IMPROVEMENT", x_["best"], x_["best_v"]),
            (ak["scope"], x_["scope"], x_[ak["scope"]].format(fewer=ak["sets_with_fewer_options_tested"], tested=ak["tested"], total=ak["sets_total"]))]
    return (f'<section data-answer-kinds="{e(ak["scope"])}"><h3>{e(x_["h"])}</h3><dl>' + "".join(f'<dt data-answer-kind="{e(k)}">{e(h)}</dt><dd>{e(v)}</dd>' for k, h, v in rows) + "</dl></section>")


def v_recovery(desk, lang, q, csrf, flash=None):
    rec = V._pid(desk, q); pid = rec["id"]; st = R.ResearchStore(desk.root); plan_id = q1(q, "plan")
    out = [f'<h1>{e(t("recovery", lang))}</h1><p>{e(t("recovery_lead", lang))}</p>', _nav(lang, pid, plan_id)]
    plans = _plans(desk, pid)
    out.append(V.fm("/project/funding/recovery", lang, V.hid("pid", pid) + f'<label>{e(t("plans", lang))}<select name="plan">' + "".join(f'<option value="{K.esc_exact(r_["id"])}"{" selected" if r_["id"] == plan_id else ""}>{e(r_["name"])}</option>' for r_ in plans) + "</select></label>", csrf, button=t("start", lang), method="get"))
    if plan_id:
        r_ = st.history(plan_id)[-1]; b = F.plan_body(r_); opts = b.get("options") or []; obs = [o["id"] for o in b.get("obligations") or []]
        tgt = q1(q, "fpt")
        out.append(V.fm("/project/funding/recovery", lang, V.hid("pid", pid) + V.hid("plan", plan_id) + V.hid("go", "1") + f'<label>{e(t("target", lang))}<select name="fpt"><option value="">{e(t("all_listed", lang))}</option>' + "".join(f'<option value="{K.esc_exact(o)}"{" selected" if o == tgt else ""}>{e(o)}</option>' for o in obs) + "</select></label>", csrf, button=t("search", lang), method="get"))
        if q1(q, "go") and opts:
            base = {k: v for k, v in b.items() if k != "options"}
            rc = F.recover(base, opts, target=tgt or None)
            rows = []
            for row in rc["rows"]:
                act = ""
                if row["status"] == "MEETS" and row["set"] in rc["minimal"]:
                    wp = F.witness_plan(base, opts, row["set"], rc); tok = F.preview(wp)["token"]
                    act = f'<form method="post" action="{e(K.href("/project/funding/witness/save", lang, {}))}">{V.hid("csrf", csrf)}{V.hid("pid", pid)}{V.hid("plan", plan_id)}{V.hid("rev", str(r_["revision"]))}{V.hid("fpt", tgt)}{V.hid("set", ",".join(row["set"]))}{V.hid("token", tok)}<button>{e(t("save_set", lang))}</button></form>'
                rows.append([e(", ".join(row["set"]) or "∅"), f'<span data-status="{e(row["status"])}">{e(wd(row["status"], lang) if row["status"] != "INVALID" else t("invalid", lang))}</span>', e(", ".join(wd(p, lang) for p in row.get("problems") or [])), act])
            out.append(K.table(t("set", lang), [t("set", lang), t("state", lang), "", ""], rows, numeric_from=9))
            out.append(f'<p>{e(rc["claim_text"] if lang != "fr" else "les plus petits parmi les ensembles testés des options listées")} — {rc["tested"]}/{rc["sets_total"]} {e(t("tested", lang))}</p>')
            out.append(f'<p class="mut" data-recovery-scope="{"MINIMUM_COUNT_ONLY" if rc["minimal"] else ("STOPPED" if rc["stopped"] else "NONE_MEETS")}">{e(F.recovery_scope_text(rc, lang))}</p>')      # R03-44 yd (YD-RECOVERY-SCOPE-01)
            out.append(recovery_kinds_html(rc, lang))                          # R03-45 ze (order §19)
            if rc["untested_sets"]:
                out.append(f'<details><summary>{e(t("untested", lang))}{_frtypo.colon(lang)} {len(rc["untested_sets"])}</summary><ul class=c>' + "".join(f'<li data-untested="1">{e(", ".join(x) or "-")}</li>' for x in rc["untested_sets"]) + "</ul></details>")
        elif not opts:
            out.append(f'<p>{e("This plan lists no options; add them in the editor under Options." if lang != "fr" else "Ce plan ne liste aucune option ; ajoutez-les dans l’éditeur, section Options.")}</p>')
    return shell(lang, t("recovery", lang), "".join(out) + _back(lang, pid), q, flash=flash)


def derived_staleness(desk, plan) -> dict | None:
    """R03-42 we (R0342-WE-STALE-DERIVED): a recovery witness or inverse draft records the plan revision it was searched on and the source
    states then. When that plan has a newer revision, or a cited source's state changed, the saved answer is not re-derived: it is marked
    stale and the same search is offered on the current revision. Reads only; nothing is recomputed or saved here."""
    d = plan.get("derived_from") or {}
    if desk is None or not (d.get("recovery_witness") or d.get("inverse")):
        return None
    src = d.get("from_record") or {}; out = {"newer": None, "source_changed": False}
    try:
        hist = R.ResearchStore(desk.root).history(src.get("id"))
    except (DeltaRefusal, KeyError, ValueError, TypeError):
        hist = []
    if hist and int(hist[-1]["revision"]) > int(src.get("revision") or 0):
        out["newer"] = int(hist[-1]["revision"])
    if d.get("inverse") and d.get("source_state_digest") and hist:
        from v9.delta import citectx as CX, finverse as FI
        try:
            out["source_changed"] = FI.ctx_digest(CX.plan_context_states(desk, F.plan_body(next(h for h in hist if int(h["revision"]) == int(src.get("revision") or 0))))) != d["source_state_digest"]
        except (DeltaRefusal, StopIteration, KeyError, ValueError, TypeError):
            out["source_changed"] = False
    return out if (out["newer"] or out["source_changed"]) else None


def _again_link(lang, pid, plan) -> str:
    d = plan.get("derived_from") or {}; src = d.get("from_record") or {}; fr = lang == "fr"
    if d.get("recovery_witness"):
        return V.a("/project/funding/recovery", lang, "Relancer la même recherche sur la version actuelle" if fr else "Run the same search on the current revision", pid=pid, plan=src.get("id") or "", fpt="" if d.get("target") in (None, "ALL_LISTED") else d["target"], go="1")
    dom = d.get("domain") or {}; v = d.get("variable") or {}; kw = {"pid": pid, "plan": src.get("id") or "", "rcpt": v.get("id") or "", "fpt": "" if d.get("target") in (None, "ALL_LISTED") else d["target"], "cap": str(d.get("cap") or ""), "go": "1"}
    if dom.get("kind") == "LIST":
        kw |= {"vals": "; ".join(str(x) for x in dom.get("values") or [])}
    else:
        kw |= {"lo": str(dom.get("lower")), "hi": str(dom.get("upper"))} | ({"stp": str(dom.get("step"))} if dom.get("kind") == "STEP" else {})
    return V.a("/project/funding/inverse", lang, "Relancer la même recherche sur la version actuelle" if fr else "Run the same search on the current revision", **kw)


def derived_html(lang, plan, res, *, desk=None, pid="") -> str:
    """R03-27 W03 d: a saved recovery witness or bounded-inverse draft states the plan version it came from and the finite search
    that found it (listed options or the searched range, step, cap, values evaluated), and its forward result is rechecked against the
    result recorded when it was tested. Tested minimality only: no optimum, no guarantee that a receipt occurs."""
    d = plan.get("derived_from") or {}
    if not (d.get("recovery_witness") or d.get("inverse")):
        return ""
    fr = lang == "fr"; src = d.get("from_record") or {}; cl = " :" if fr else ":"
    rep = "REPRODUCED" if res.get("result_digest") == d.get("tested_result_digest") else "NOT_REPRODUCED"
    rw = {"REPRODUCED": "reproduit (mêmes données, même résultat)" if fr else "reproduced (same inputs, same result)", "NOT_REPRODUCED": "NON reproduit" if fr else "NOT reproduced"}[rep]
    if d.get("recovery_witness"):
        what = (f'{"Ensemble d’options sélectionné" if fr else "Selected option set"}{cl} <span data-derived-set="{e(",".join(d.get("selected") or []))}">{e(", ".join(d.get("selected") or []))}</span> — '
                + e("le plus petit parmi les ensembles testés des options listées (pas un optimum global ni une recommandation)" if fr else "smallest among the TESTED sets of the listed options (not a global optimum or a recommendation)"))
    elif (d.get("domain") or {}).get("kind") == "LIST":                      # R03-28 W02 d: a listed domain is shown as the list, never as a step-1 range
        dom = d["domain"]; v = d.get("variable") or {}; thr = d.get("threshold"); jl = lambda xs: (" ; " if fr else ", ").join(str(x) for x in xs)
        ev = d.get("evaluated") or []; failing = [x for x in ev if str(x) != str(thr)]; ne = d.get("not_evaluated") or []
        what = (f'{"Inverse borné sur" if fr else "Bounded inverse on"} {e(v.get("id") or "")} ({e(v.get("collection") or "")}.{e(v.get("field") or "")}){cl} '
                + f'<span data-derived-list="{e(";".join(str(x) for x in dom.get("values") or []))}" data-derived-cap="{e(str(d.get("cap")))}">{"valeurs listées" if fr else "listed values"} [{e(jl(dom.get("values") or []))}], {"plafond" if fr else "cap"} {e(str(d.get("cap")))}</span> — '
                + f'<span data-derived-threshold="{e(str(thr))}">{e("plus petite valeur listée suffisante" if fr else "smallest sufficient listed value")} {e(str(thr))}</span>; '
                + f'<span data-derived-evaluated="{e(";".join(str(x) for x in ev))}">{e("évaluées et en échec" if fr else "evaluated and failing")} {e(jl(failing) or "—")}</span>; '
                + f'<span data-derived-not-evaluated="{e(";".join(str(x) for x in ne))}">{e("non évaluées" if fr else "not evaluated")} {e(jl(ne) or "—")}</span>; '
                + e("rien n’est affirmé pour les montants non listés ni qu’un encaissement aura lieu" if fr else "nothing is claimed for unlisted amounts or that a receipt will occur"))
    else:                                                                       # R03-42 we (R0342-WE-STEP-DERIVED): a STEP domain (R03-37) has decimal bounds and its own step;
        dom = d.get("domain") or {}; v = d.get("variable") or {}; lo, hi, thr = dom.get("lower"), dom.get("upper"), d.get("threshold")       # int() of them raised and the
        stp = w.q(str(dom.get("step") or "1")); ns = lambda z: num(w.xs(z), lang)                    # noqa: E731   step was always shown as 1
        below = (f'{ns(w.q(str(lo)))}–{ns(w.q(str(thr)) - stp)}' if thr is not None and lo is not None and w.q(str(thr)) > w.q(str(lo)) else "—")
        what = (f'{"Inverse borné sur" if fr else "Bounded inverse on"} {e(v.get("id") or "")} ({e(v.get("collection") or "")}.{e(v.get("field") or "")}){cl} '
                + f'<span data-derived-range="{e(str(lo))}:{e(str(hi))}:{e(w.xs(stp))}:{e(str(d.get("cap")))}">{"intervalle" if fr else "range"} [{e(ns(w.q(str(lo))))}, {e(ns(w.q(str(hi))))}], {"pas" if fr else "step"} {e(ns(stp))}, {"plafond" if fr else "cap"} {e(str(d.get("cap")))}</span> — '
                + f'<span data-derived-threshold="{e(str(thr))}">{e("premier montant permis suffisant" if fr else "first sufficient permitted amount")} {e(ns(w.q(str(thr))))}</span>; '
                + e(f'{"montants permis évalués et en échec" if fr else "permitted amounts evaluated and failing"} {below}; {"les montants entre deux pas n’ont pas été évalués ; rien n’est affirmé hors de l’intervalle ni qu’un encaissement aura lieu" if fr else "amounts between two steps were not evaluated; nothing is claimed outside the range or that a receipt will occur"}'))
    stale = derived_staleness(desk, plan); st_html = ""
    if stale:                                                                   # R03-42 we: a saved answer from an older revision or source state says so
        why = []
        if stale["newer"]:
            why.append(f'{src.get("id")} a maintenant la version {stale["newer"]}\u00a0; cette réponse a été trouvée sur la version {src.get("revision")}' if fr else f'{src.get("id")} now has revision {stale["newer"]}; this answer was found on revision {src.get("revision")}')
        if stale["source_changed"]:
            why.append("l’état d’une source citée a changé depuis la recherche" if fr else "the state of a cited source changed since the search")
        st_html = (f'<p class="flash" role="status" data-derived-stale="{"NEWER_REVISION" if stale["newer"] else ""}{"+" if stale["newer"] and stale["source_changed"] else ""}{"SOURCE_STATE_CHANGED" if stale["source_changed"] else ""}">'
                   + e(("Réponse périmée\u00a0: " if fr else "Stale answer: ") + ("\u00a0; " if fr else "; ").join(why) + (". Elle n’est pas recalculée ici\u00a0; la recherche n’est pas refaite automatiquement." if fr else ". It is not recalculated here; the search is not rerun automatically.")) + f' {_again_link(lang, pid, plan) if pid else ""}</p>')
    return (st_html + f'<section data-derived="{"RECOVERY_WITNESS" if d.get("recovery_witness") else "INVERSE"}"><h3>{e("Dérivé de" if fr else "Derived from")}</h3><p>{e(src.get("id") or "")} v{e(str(src.get("revision") or ""))} · '
            + f'{e("cible" if fr else "target")} {e(d.get("target") or ("toutes les obligations listées" if fr else "every listed obligation"))}</p><p>{what}</p>'
            + f'<p data-derived-replay="{rep}">{e("Recalcul direct comparé au résultat testé" if fr else "Forward recalculation against the tested result")}{cl} {e(rw)}</p></section>')


def warnings_html(lang, plan) -> str:
    """R03-16B-FIX F15.05: an assumption whose supporting context was revised keeps its value; the change is shown, never applied."""
    ws = [x for x in F._context_items(plan) if isinstance(x.get("context_warning"), dict)]
    if not ws:
        return ""
    li = "".join(f'<li data-context-warning="{e(x.get("id") or x.get("key"))}">{e(x.get("id") or x.get("key"))}{_frtypo.colon(lang)} {e(t("ctx_changed", lang))} ({num(x["context_warning"].get("old_value"), lang)} → {num(x["context_warning"].get("new_value"), lang)}){_frtypo.sep(lang).rstrip()} {e(t("kept_assumption", lang))} ({num(x["context_warning"].get("kept_value"), lang)}).</li>' for x in ws)
    return f'<ul class="c una" role="note">{li}</ul>'


def post(desk, path, form, multi, lang, csrf):
    st = R.ResearchStore(desk.root); pq = {k: [v] for k, v in form.items() if k != "csrf"}
    try:
        rec = P.get(desk, form["pid"]); pid = rec["id"]
        if path in ("/project/funding/debt/save", "/project/funding/dilution/save"):     # R03-49 wd: saved financing terms (fterms_view.post)
            from v9.delta import fterms_view as FT
            return FT.post(desk, path, form, lang, csrf)
        if path == "/project/funding/undated/save":                               # R03-49 wx: saved undated bounds = a new plan version (confirm)
            from v9.delta import fterms_view as FT
            return FT.post_undated(desk, form, lang, csrf)
        if path == "/project/funding/inverse/pair":
            safe = {k: v for k, v in pq.items() if k in ("pid", "plan", "left", "right", "xs", "ys", "rev")}
            return ("html", 200, v_inverse(desk, lang, safe, csrf, paired=True))
        if path == "/project/funding/brief/save":                                  # R03-16B-FIX: a saved brief of this exact plan version
            from v9.delta import fbrief as FB
            r_ = st.get(form["plan"], int(form["rev"])); FB.save(desk, r_, project=pid)
            return ("redirect", K.href("/project/funding", lang, {"pid": pid, "plan": r_["id"], "rev": r_["revision"], "fpm": "brief"}))
        if path in ("/project/funding/rules/preview", "/project/funding/rules/save"):   # R03-49 wf: a saved reading rule = a new plan version (preview -> confirm)
            from v9.delta import fstated_view as SV
            if path.endswith("/preview"):
                return ("html", 200, SV.preview_page(desk, lang, form, csrf))
            r_ = SV.save(desk, form, lang)
            return ("redirect", K.href("/project/funding", lang, {"pid": pid, "plan": r_["id"], "rev": r_["revision"]}))
        if path == PREVIEW_PATH:                                                     # R03-44 yi (order §20): edit / add row / preview by POST; nothing is saved here
            q = {k: v for k, v in multi.items() if k not in ("csrf", "lang")}
            if q1(q, "fpm") not in ("edit", "preview"):
                q["fpm"] = ["preview"]
            return ("html", 200, v_funding(desk, lang, q, csrf))
        if path == "/project/funding/save":
            parent = st.get(form["plan"], int(form["rev"])) if form.get("plan") and form.get("rev", "").isdecimal() else None
            pq = _relocale(pq, lang)
            plan = bind_contexts(desk, carry_base(desk, plan_from_form(pq, lang), pq))
            r_ = F.save(desk, plan, form.get("token", ""), parent=parent, project=pid, name=plan["label"])
            return ("redirect", K.href("/project/funding", lang, {"pid": pid, "plan": r_["id"]}))
        if path == "/project/funding/inverse/save":                               # R03-19 W02: a selected THRESHOLD_FOUND value as an ordinary new draft
            from v9.delta import citectx as CX, finverse as FI
            src = st.get(form["plan"], int(form["rev"]))
            r_ = FI.save_draft(desk, src, form.get("rcpt"), form.get("lo"), form.get("hi"), form.get("cap"), target=form.get("fpt") or None, value=form.get("x"), inverse_token=form.get("itok", ""),
                               preview_token=form.get("token", ""), project=pid, context_states=CX.plan_context_states(desk, F.plan_body(src)),
                               values=form.get("vals") if (form.get("vals") or "").strip() else None, lang=lang, step=form.get("stp") or None)
            return ("redirect", K.href("/project/funding", lang, {"pid": pid, "plan": r_["id"]}))
        if path == "/project/funding/witness/save":
            src = st.get(form["plan"], int(form["rev"])); b = F.plan_body(src); base = {k: v for k, v in b.items() if k != "options"}
            sel = [x for x in form.get("set", "").split(",") if x]; rc = F.recover(base, b.get("options") or [], target=form.get("fpt") or None)
            wp = F.witness_plan(base, b.get("options") or [], sel, rc); wp["derived_from"]["from_record"] = {"id": src["id"], "revision": src["revision"]}
            r_ = F.save(desk, wp, form.get("token", ""), project=pid, name=wp["label"])
            return ("redirect", K.href("/project/funding", lang, {"pid": pid, "plan": r_["id"]}))
        if path == "/project/funding/migrate":
            cal = st.history(form["sc"])[-1]; alts = [r_ for r_ in st.current("FINANCING") if r_["body"].get("project") == pid]
            from v9.delta import financing as FN
            plan = F.migrate_legacy({k: v for k, v in cal["body"].items() if k not in ("project", "derived_from")}, [FN._alt_body(a) for a in alts])
            plan["derived_from"] = {"migration": "explicit opt-in", "calendar": {"id": cal["id"], "revision": cal["revision"]}, "alternatives": [{"id": a["id"], "revision": a["revision"]} for a in alts]}
            r_ = F.save(desk, plan, F.preview(plan)["token"], project=pid, name=plan["label"])
            return ("redirect", K.href("/project/funding", lang, {"pid": pid, "plan": r_["id"]}))
        return ("html", 404, b"not found")
    except (DeltaRefusal, ValueError, KeyError, ArithmeticError) as exc:
        from v9.delta import web as _web
        if _web._stored_fault(exc, form):                                       # R03-39 W02: a damaged stored file, not the user's input
            raise
        msg = refusal(exc, lang) if isinstance(exc, DeltaRefusal) else ("Saisie invalide\u00a0: " if lang == "fr" else "Invalid input: ") + str(exc)
        if not form.get("pid"):
            return ("html", 409, V.shell(lang, "YUCLAW", f'<p class="flash" role="alert">{e(msg)}</p>', {}))
        if path == "/project/funding/save":
            pq["fpm"] = ["edit"]; pq.pop("token", None)
            if isinstance(exc, DeltaRefusal) and exc.code == "FPLAN_STALE_TARGET" and form.get("plan"):        # R03-43 xe (R0343-XE-STALE-01): the way out of a stale tab
                pq["stale_latest"] = [str(st.history(form["plan"])[-1]["revision"])]
        try:
            if path == "/project/funding/inverse/save":
                pq["go"] = ["1"]
            return ("html", 409, {"/project/funding/witness/save": v_recovery, "/project/funding/inverse/save": v_inverse}.get(path, v_funding)(desk, lang, pq, csrf, flash=msg))
        except (DeltaRefusal, ValueError, KeyError):
            return ("html", 409, V.shell(lang, "YUCLAW", f'<p class="flash" role="alert">{e(msg)}</p>', {}))


# ---------------------------------------------------------------- R03-19 W02: bounded one-variable receipt inverse (A06.03)
INV = {"en": {"h": "Smallest tested receipt (bounded inverse)", "lead": "Varies one listed, unrestricted receipt of this plan from the lower to the upper bound, in ascending order, over whole numbers or the permitted step you state (amounts between two steps are not evaluated), with everything else fixed. "
                    "It reports the first value at which the target is paid when due in every tested scenario, or why no such value is claimed. Limits: at most 1,001 values and 1,001 evaluations. Nothing is saved unless you save a found value as a new draft.",
              "receipt": "Receipt to vary", "lo": "Lower bound (whole number, plan money unit)", "hi": "Upper bound (whole number)", "cap": "Evaluation cap (1–1,001)", "go": "Search", "none": "This plan lists no receipt to vary.",
              "baseline": "Unchanged plan (evaluated first, separately)", "trace": "Evaluated values", "value": "Value", "status": "Result", "first_unmet": "First unpaid listed payment", "end_cash": "Cash at end of horizon",
              "reused": "unchanged plan's result reused", "untested": "Not evaluated", "save": "Save this value as a new plan draft", "tech": "Technical details", "outcome": "Outcome",
              "MEETS": "target paid when due", "DOES_NOT_MEET": "target not paid when due", "INVALID": "not decidable / invalid",
              "THRESHOLD_FOUND": "First satisfying value found", "ALREADY_SATISFIED": "Already satisfied — no search needed", "NO_SOLUTION": "No value in the domain satisfies the target",
              "INCOMPLETE_AT_CAP": "Incomplete: the evaluation cap ended the search", "INVALID_CANDIDATE": "No result: the request or an evaluation is not sound",
              "s_found": "{r} = {x} is the first permitted amount (step {S}) from {L} to {U} at which the target is paid when due; every permitted amount from {L} to {xm} was evaluated and failed. Amounts between two permitted amounts were not evaluated.",
              "s_found_lo": "{r} = {x}, the lower bound, satisfies the target. Nothing is claimed below {L} or between permitted amounts (step {S}).",
              "s_already": "The unchanged plan already satisfies the target with {r} = {b}. No search was run; this is not a claim that {b} is the smallest amount.",
              "s_none": "Every permitted amount (step {S}) from {L} to {U} was evaluated and none satisfies the target. Nothing is said about amounts between them or outside this domain.",
              "s_cap": "No permitted amount (step {S}) from {L} to {a} satisfies the target. {u} to {U} were not evaluated (cap {C}); no conclusion about them.",
              "s_invalid": "No threshold is reported.", "late": "A receipt dated after a payment cannot pay it: each value is judged on the dated result, not the ending cash.",
              "INVALID_REQUEST": "invalid request", "INVALID_BASELINE": "the unchanged plan is not valid or not computed", "PREDICATE_UNDECIDABLE": "the target's result is not decidable for the unchanged plan",
              "VARIABLE_NOT_FOUND": "no such receipt", "FINANCING_RECEIPT_OUT_OF_SCOPE": "a draw or financing receipt has dependent obligations (outside this contract)",
              "PRINCIPAL_OR_DEPENDENT_TERMS": "the receipt carries principal, interest, fee, share or conversion terms", "RECEIPT_USES_UNKNOWN": "the receipt's permitted uses are unknown",
              "UNSUPPORTED_RESTRICTION": "the receipt is restricted to certain uses (only unrestricted receipts)", "CURRENCY_MISMATCH": "the receipt's currency differs from the plan's",
              "UNIT_MISMATCH": "the receipt states another money unit", "ENTITY_MISMATCH": "the receipt is held by another entity", "SOURCE_STATED_AMOUNT": "a source-stated amount is not varied",
              "CHRONOLOGY_UNKNOWN": "the receipt's date or timing, or the opening date, is unknown", "CHRONOLOGY_OUTSIDE_PLAN": "the receipt is dated outside the plan's timeline",
              "CONDITIONAL_VALUE": "the receipt has a conditional example value", "SOURCE_CONTEXT_NOT_SUPPORTED": "a cited source context is not currently supported",
              "CANDIDATE_VALIDATION_FAILED": "a candidate value failed validation", "CANDIDATE_UNDECIDABLE": "a candidate's result is not decidable", "RUN_INTERRUPTED": "the search was interrupted",
              "MINIMUM_AT_DOMAIN_BOUNDARY": "minimum at the domain's lower bound", "CAP_REACHED": "cap reached",
              "vals": "Or a list of values (whole numbers, any spacing; separate with ';' — leave both bounds empty)", "dv": "Show the domain (nothing is run)",
              "dom_h": "Domain to evaluate", "dom_list": "Listed values (ascending, each once)", "dom_range": "Range", "dom_sub": "submitted", "dom_uniq": "distinct", "dom_dup": "duplicates removed (never evaluated twice)",
              "dom_cap": "evaluation cap", "dom_plan": "At most {n} listed value(s) will be evaluated, in ascending order, after the unchanged plan is evaluated separately.", "dom_go": "Search these values",
              "dom_eval": "Evaluated", "dom_not": "Not evaluated", "INVALID_DOMAIN": "the listed domain is not valid",
              "s_found_list": "{r} = {x} is the smallest listed value at which the target is paid when due; every smaller listed value ({below}) was evaluated and failed. Nothing is claimed for amounts that were not listed.",
              "s_found_list_lo": "{r} = {x}, the smallest listed value, satisfies the target. Nothing is claimed below it or for amounts that were not listed.",
              "s_none_list": "Every listed value ({vals}) was evaluated and none satisfies the target. Nothing is said about amounts that were not listed.",
              "s_cap_list": "None of the evaluated listed values ({ev}) satisfies the target. {un} were not evaluated (cap {C}); no conclusion about them — this is not a no-solution result."},
       "fr": {"h": "Plus petit encaissement testé (inverse borné)", "lead": "Fait varier un encaissement listé et non affecté de ce plan de la borne inférieure à la borne supérieure, dans l’ordre croissant, sur les nombres entiers ou selon le pas permis indiqué (les montants entre deux pas ne sont pas évalués), tout le reste étant fixe. "
                    "Indique la première valeur pour laquelle la cible est payée à l’échéance dans chaque scénario testé, ou pourquoi aucune valeur n’est affirmée. Limites : 1\u00a0001 valeurs et 1\u00a0001 évaluations au plus. Rien n’est enregistré sauf si vous enregistrez une valeur trouvée comme nouveau brouillon.",
              "receipt": "Encaissement à faire varier", "lo": "Borne inférieure (nombre entier, unité monétaire du plan)", "hi": "Borne supérieure (nombre entier)", "cap": "Plafond d’évaluations (1 à 1\u00a0001)", "go": "Rechercher", "none": "Ce plan ne liste aucun encaissement à faire varier.",
              "baseline": "Plan inchangé (évalué d’abord, séparément)", "trace": "Valeurs évaluées", "value": "Valeur", "status": "Résultat", "first_unmet": "Premier paiement listé impayé", "end_cash": "Trésorerie en fin d’horizon",
              "reused": "résultat du plan inchangé réutilisé", "untested": "Non évaluées", "save": "Enregistrer cette valeur comme nouveau brouillon de plan", "tech": "Détails techniques", "outcome": "Résultat de la recherche",
              "MEETS": "cible payée à l’échéance", "DOES_NOT_MEET": "cible non payée à l’échéance", "INVALID": "non décidable / non valide",
              "THRESHOLD_FOUND": "Première valeur satisfaisante trouvée", "ALREADY_SATISFIED": "Déjà satisfait — aucune recherche nécessaire", "NO_SOLUTION": "Aucune valeur du domaine ne satisfait la cible",
              "INCOMPLETE_AT_CAP": "Incomplet : le plafond d’évaluations a arrêté la recherche", "INVALID_CANDIDATE": "Aucun résultat : la demande ou une évaluation n’est pas fiable",
              "s_found": "{r} = {x} est le premier montant permis (pas de {S}) de {L} à {U} pour lequel la cible est payée à l’échéance ; chaque montant permis de {L} à {xm} a été évalué et a échoué. Les montants situés entre deux montants permis n’ont pas été évalués.",
              "s_found_lo": "{r} = {x}, la borne inférieure, satisfait la cible. Rien n’est affirmé en dessous de {L} ni entre les montants permis (pas de {S}).",
              "s_already": "Le plan inchangé satisfait déjà la cible avec {r} = {b}. Aucune recherche n’a été lancée ; {b} n’est pas présenté comme le plus petit montant.",
              "s_none": "Chaque montant permis (pas de {S}) de {L} à {U} a été évalué et aucun ne satisfait la cible. Rien n’est dit des montants intermédiaires ni des valeurs hors de ce domaine.",
              "s_cap": "Aucun montant permis (pas de {S}) de {L} à {a} ne satisfait la cible. Les valeurs de {u} à {U} n’ont pas été évaluées (plafond {C}) ; aucune conclusion à leur sujet.",
              "s_invalid": "Aucun seuil n’est indiqué.", "late": "Un encaissement daté après un paiement ne peut pas le payer : chaque valeur est jugée sur le résultat daté, pas sur la trésorerie finale.",
              "INVALID_REQUEST": "demande non valide", "INVALID_BASELINE": "le plan inchangé n’est pas valide ou pas calculé", "PREDICATE_UNDECIDABLE": "le résultat de la cible n’est pas décidable pour le plan inchangé",
              "VARIABLE_NOT_FOUND": "encaissement introuvable", "FINANCING_RECEIPT_OUT_OF_SCOPE": "un tirage ou un encaissement de financement a des obligations liées (hors de ce contrat)",
              "PRINCIPAL_OR_DEPENDENT_TERMS": "l’encaissement porte des conditions de principal, d’intérêts, de frais, d’actions ou de conversion", "RECEIPT_USES_UNKNOWN": "les emplois autorisés de l’encaissement sont inconnus",
              "UNSUPPORTED_RESTRICTION": "l’encaissement est affecté à certains emplois (seuls les encaissements non affectés)", "CURRENCY_MISMATCH": "la devise de l’encaissement diffère de celle du plan",
              "UNIT_MISMATCH": "l’encaissement indique une autre unité monétaire", "ENTITY_MISMATCH": "l’encaissement est détenu par une autre entité", "SOURCE_STATED_AMOUNT": "un montant tiré d’une source n’est pas modifié",
              "CHRONOLOGY_UNKNOWN": "la date ou le calendrier de l’encaissement, ou la date d’ouverture, est inconnu", "CHRONOLOGY_OUTSIDE_PLAN": "l’encaissement est daté hors de la période du plan",
              "CONDITIONAL_VALUE": "l’encaissement a une valeur d’exemple conditionnelle", "SOURCE_CONTEXT_NOT_SUPPORTED": "un contexte de source cité n’est pas actuellement étayé",
              "CANDIDATE_VALIDATION_FAILED": "une valeur candidate n’a pas passé la validation", "CANDIDATE_UNDECIDABLE": "le résultat d’une valeur candidate n’est pas décidable", "RUN_INTERRUPTED": "la recherche a été interrompue",
              "MINIMUM_AT_DOMAIN_BOUNDARY": "minimum à la borne inférieure du domaine", "CAP_REACHED": "plafond atteint",
              "vals": "Ou une liste de valeurs (nombres entiers, tout écart ; séparez par « ; » — laissez les deux bornes vides)", "dv": "Afficher le domaine (rien n’est calculé)",
              "dom_h": "Domaine à évaluer", "dom_list": "Valeurs listées (croissantes, chacune une fois)", "dom_range": "Intervalle", "dom_sub": "soumises", "dom_uniq": "distinctes", "dom_dup": "doublons retirés (jamais évalués deux fois)",
              "dom_cap": "plafond d’évaluations", "dom_plan": "Au plus {n} valeur(s) listée(s) seront évaluées, dans l’ordre croissant, après l’évaluation séparée du plan inchangé.", "dom_go": "Rechercher ces valeurs",
              "dom_eval": "Évaluées", "dom_not": "Non évaluées", "INVALID_DOMAIN": "le domaine listé n’est pas valide",
              "s_found_list": "{r} = {x} est la plus petite valeur listée pour laquelle la cible est payée à l’échéance ; chaque valeur listée plus petite ({below}) a été évaluée et a échoué. Rien n’est affirmé pour les montants non listés.",
              "s_found_list_lo": "{r} = {x}, la plus petite valeur listée, satisfait la cible. Rien n’est affirmé en dessous ni pour les montants non listés.",
              "s_none_list": "Chaque valeur listée ({vals}) a été évaluée et aucune ne satisfait la cible. Rien n’est dit des montants non listés.",
              "s_cap_list": "Aucune des valeurs listées évaluées ({ev}) ne satisfait la cible. {un} n’ont pas été évaluées (plafond {C}) ; aucune conclusion à leur sujet — ce n’est pas une absence de solution."}}
REFUSALS_FR.update({"INVERSE_STALE": "Le plan, ses sources ou la demande ont changé depuis l’affichage du résultat ; relancez la recherche. Rien n’a été enregistré.",
                    "INVERSE_NOT_SAVABLE": "Seule une première valeur satisfaisante peut être enregistrée. Rien n’a été enregistré.",
                    "INVERSE_NOT_REPRODUCED": "Le brouillon n’a pas reproduit le résultat choisi. Rien n’a été enregistré."})


def ti(k, lang):
    return INV["fr" if lang == "fr" else "en"].get(k, k)


def _inv_statement(res, lang):
    o = res["outcome"]; f = lambda v: num(v, lang); r = res["variable"]["id"]; dm = res.get("domain") or {}
    jl = lambda xs: " ; ".join(f(str(v)) for v in xs) if lang == "fr" else ", ".join(f(str(v)) for v in xs)
    if dm.get("kind") == "LIST" and o in ("THRESHOLD_FOUND", "NO_SOLUTION", "INCOMPLETE_AT_CAP"):         # R03-28 W02: listed domain
        ev = [t_["value"] for t_ in res.get("tested") or []]
        if o == "THRESHOLD_FOUND":
            return ti("s_found_list_lo" if res.get("reason") == "MINIMUM_AT_DOMAIN_BOUNDARY" else "s_found_list", lang).format(r=r, x=f(res["threshold"]), below=jl(ev[:-1]))
        if o == "NO_SOLUTION":
            return ti("s_none_list", lang).format(vals=jl(dm["values"]))
        return ti("s_cap_list", lang).format(ev=jl(ev), un=jl(res.get("untested") or []), C=f(str(res["cap"])))
    S = f(str(dm.get("step") or "1"))                                             # R03-42 we: a range result names its permitted step; amounts between steps were never evaluated
    if o == "THRESHOLD_FOUND":
        x = res["threshold"]; below = [t_["value"] for t_ in res.get("tested") or []][-2:-1]
        return ti("s_found_lo" if res.get("reason") == "MINIMUM_AT_DOMAIN_BOUNDARY" else "s_found", lang).format(r=r, x=f(str(x)), L=f(str(dm["lower"])), U=f(str(dm["upper"])), xm=f(str(below[0])) if below else "", S=S)
    if o == "ALREADY_SATISFIED":
        return ti("s_already", lang).format(r=r, b=f(res["baseline_amount"]))
    if o == "NO_SOLUTION":
        return ti("s_none", lang).format(L=f(str(dm["lower"])), U=f(str(dm["upper"])), S=S)
    if o == "INCOMPLETE_AT_CAP":
        u = res["untested"][0]
        return ti("s_cap", lang).format(L=f(str(dm["lower"])), a=f((res.get("tested") or [{"value": str(dm["lower"])}])[-1]["value"]), u=f(str(u)), U=f(str(dm["upper"])), C=f(str(res["cap"])), S=S)
    return ti("s_invalid", lang) + " " + ti(res.get("reason"), lang) + "."


def domain_html(lang, dom, cap, *, evaluated=None) -> str:
    """R03-28 W02 b: the canonical domain and the evaluation cap, shown before anything runs and again with the result.
    Submitted, distinct and evaluated values are counted separately; a duplicate is never evaluated twice."""
    fr = lang == "fr"; jl = lambda xs: (" ; " if fr else ", ").join(num(str(v), lang) for v in xs); cl = " :" if fr else ":"
    if dom.get("kind") == "LIST":
        vals = dom["values"]; n = min(int(cap), len(vals)) if str(cap or "").isdecimal() else len(vals)
        rows = [f'<p data-domain-list="{e(";".join(str(v) for v in vals))}">{e(ti("dom_list", lang))}{cl} <b>{e(jl(vals))}</b></p>',
                f'<p data-domain-counts="{dom["submitted_count"]}:{dom["size"]}:{len(evaluated) if evaluated is not None else ""}">{dom["submitted_count"]} {e(ti("dom_sub", lang))} · {dom["size"]} {e(ti("dom_uniq", lang))}'
                + (f' · {len(evaluated)} {e(ti("dom_eval", lang).lower())}' if evaluated is not None else "") + (f' · {e(ti("dom_dup", lang))}{cl} {e(jl(dom["duplicates_removed"]))}' if dom.get("duplicates_removed") else "") + "</p>",
                f'<p data-domain-cap="{e(str(cap))}">{e(ti("dom_cap", lang))}{cl} {num(str(cap), lang)} — {e(ti("dom_plan", lang).format(n=n))}</p>']
        if evaluated is not None:
            rows.append(f'<p data-domain-evaluated="{e(";".join(str(v) for v in evaluated))}">{e(ti("dom_eval", lang))}{cl} {e(jl(evaluated)) or "—"}</p>')
    else:
        rows = [f'<p data-domain-range="{e(str(dom.get("lower")))}:{e(str(dom.get("upper")))}">{e(ti("dom_range", lang))}{cl} [{num(str(dom.get("lower")), lang)}, {num(str(dom.get("upper")), lang)}], {"pas" if fr else "step"} {num(str(dom.get("step") or 1), lang)} · {dom.get("size")} {e(ti("dom_uniq", lang))}</p>',
                f'<p data-domain-cap="{e(str(cap))}">{e(ti("dom_cap", lang))}{cl} {num(str(cap), lang)}</p>']
    return f'<section data-domain="{e(dom.get("kind") or "RANGE")}"><h3>{e(ti("dom_h", lang))}</h3>{"".join(rows)}</section>'


INVX = {"en": {"h": "What changed and what was kept", "v": "Receipt changed", "bind": "Payment that fails without the change", "unpaid": "unpaid when due", "none": "none: every listed payment is made", "b": "Before", "bb": "One permitted amount lower", "a": "With the amount found", "fixed": "Kept fixed", "kind": "Item", "amt": "Amount", "date": "Date", "or": "Basis",
                "SOURCE": "source", "DERIVED": "calculated", "ASSUMPTION": "assumption", "CUSTOMER_INPUT": "your input", "NOT_STATED": "not recorded", "obligation": "payment", "receipt": "receipt", "action": "financing action", "opening cash": "opening cash", "ref": "Search between {a} and {b} in smaller steps"},
        "fr": {"h": "Ce qui a changé et ce qui est resté fixe", "v": "Encaissement modifié", "bind": "Paiement non effectué sans ce changement", "unpaid": "impayé à l’échéance", "none": "aucun : chaque paiement listé est effectué", "b": "Avant", "bb": "Un montant permis plus bas", "a": "Avec le montant trouvé", "fixed": "Gardé fixe", "kind": "Élément", "amt": "Montant", "date": "Date", "or": "Fondement",
                "SOURCE": "source", "DERIVED": "calculé", "ASSUMPTION": "hypothèse", "CUSTOMER_INPUT": "votre donnée", "NOT_STATED": "non enregistré", "obligation": "paiement", "receipt": "encaissement", "action": "opération de financement", "opening cash": "trésorerie d’ouverture", "ref": "Chercher entre {a} et {b} par pas plus petits"}}


def explain_html(lang, res, plan) -> str:
    """R03-37 W02: the variable, what binds and why, before / one step short / after, and everything kept fixed with its basis."""
    from v9.delta import finverse as FI
    y = INVX["fr" if lang == "fr" else "en"]; x = FI.explain(plan, res); b = x["binding"]; rows = []
    src = lambda r_: e(y.get(r_["origin"], r_["origin"])) + (f' <code>{e(str((r_["source"] or {}).get("id") if isinstance(r_["source"], dict) else r_["source"]))}</code>' if r_.get("source") else "")      # noqa: E731
    for k, r_ in (("b", x["before"]), ("bb", x["just_below"]), ("a", x["after"])):
        if r_:
            fu = r_.get("first_unmet") or {}
            rows.append([f'<span data-inv-row="{k}">{e(y[k])}</span>', num(r_["value"], lang), e(ti(r_["status"], lang)), (e(f'{fu["id"]} {fu["date"]}: ') + num(fu.get("unpaid"), lang)) if fu else e(y["none"]), num(r_.get("end_cash"), lang)])
    o = [f'<section data-inverse-explain="1"><h3>{e(y["h"])}</h3><p>{e(y["v"])}: <b>{e(res["variable"]["id"])}</b> {e(K.L((x["variable"] or {}).get("label"), lang) or "")} · {e(str(x["unit"]))}</p>']
    if b:
        o.append(f'<p data-binding="{e(str(b["id"]))}">{e(y["bind"])}: <b>{e(str(b["id"]))}</b> {e(K.L(b.get("label"), lang) or "")} ({e(str(b["date"]))}, {num(str(b["amount"]), lang)}; {e(y["unpaid"])} {num(x["unpaid_before"], lang)}) — {src(b)}</p>')
    o.append(K.table(y["h"], ["", ti("value", lang), ti("status", lang), ti("first_unmet", lang), ti("end_cash", lang)], rows, numeric_from=4))
    o.append(f'<details><summary>{e(y["fixed"])} ({len(x["fixed"])})</summary>' + K.table(y["fixed"], [y["kind"], "", y["date"], y["amt"], y["or"]], [[e(y.get(r_["kind"], r_["kind"])), e(str(r_["id"])) + " " + e(K.L(r_.get("label"), lang) or ""), e(str(r_["date"] or "—")), num(str(r_["amount"]), lang) if r_["amount"] is not None else "—", src(r_)] for r_ in x["fixed"]], numeric_from=9) + "</details></section>")
    return "".join(o)


def refine_html(lang, res, st, plan) -> str:
    """After a range search: a link that searches the last failing and first passing amounts in steps 1,000 times smaller, down to one cent."""
    t_ = [x["value"] for x in res.get("tested") or []]; d = res.get("domain") or {}
    if res["outcome"] != "THRESHOLD_FOUND" or len(t_) < 2 or d.get("kind") == "LIST" or not F.is_exact(plan):
        return ""
    cur = w.q(d.get("step") or "1"); cent = w.Fraction(1, 100 * F.money_unit(plan["money_unit"])[1]); nxt = max(cur / 1000, cent)
    if nxt >= cur or (cur / nxt).denominator != 1:
        return ""
    y = INVX["fr" if lang == "fr" else "en"]
    return f'<p><a data-refine="{e(w.xs(nxt))}" href="{e(K.href("/project/funding/inverse", lang, dict(st, go="1", lo=t_[-2], hi=t_[-1], stp=w.xs(nxt), cap="1001")))}">{e(y["ref"].format(a=num(t_[-2], lang), b=num(t_[-1], lang)))}</a></p>'


def inverse_html(lang, res, *, save_form="", plan=None) -> str:
    o = res["outcome"]
    out = [f'<section aria-labelledby="inv-out" data-outcome="{e(o)}" data-reason="{e(res.get("reason") or "")}">',
           f'<h2 id="inv-out">{e(ti("outcome", lang))}{_frtypo.colon(lang)} {e(ti(o, lang))}</h2><p data-statement="1">{e(_inv_statement(res, lang))}</p>']
    if res.get("domain"):
        out.append(domain_html(lang, res["domain"], res.get("cap"), evaluated=[t_["value"] for t_ in res.get("tested") or []]))
    if o == "INVALID_CANDIDATE":
        out.append(f'<p class="flash" role="alert" data-invalid-reason="{e(res.get("reason"))}">{e(ti(res.get("reason"), lang))}{_frtypo.colon(lang)} {e(res.get("detail") or "")}</p>')
        if plan is not None:                                                  # R03-44 yd (YD-FINV-CAUSE-01): the dependence in the customer's terms
            from v9.delta import finverse as _FI
            cl_ = _FI.cause_lines(plan, res, lang)
            if cl_:
                out.append('<ul class="c" data-undecidable-cause="1">' + "".join(f"<li>{e(c_)}</li>" for c_ in cl_) + "</ul>")
    b = res.get("baseline")
    if b:
        fu = b.get("first_unmet") or {}
        out.append(f'<p data-baseline="{e(b["status"])}">{e(ti("baseline", lang))}{_frtypo.colon(lang)} {e(res["variable"]["id"])} = {num(res.get("baseline_amount"), lang)} — {e(ti(b["status"], lang))}'
                   + (f'; {e(ti("first_unmet", lang))}{_frtypo.colon(lang)} {e(fu["id"])} ({e(fu["date"])}, {num(fu.get("unpaid"), lang)})' if fu else "") + f'; {e(ti("end_cash", lang))}{_frtypo.colon(lang)} {num(b.get("end_cash"), lang)}</p>')
    rows = []
    for x in res.get("tested") or []:
        fu = x.get("first_unmet") or {}
        rows.append([num(x["value"], lang), f'<span data-status="{e(x["status"])}">{e(ti(x["status"], lang))}</span>' + (f' <small>({e(ti("reused", lang))})</small>' if x.get("reused_baseline") else ""),
                     e(f'{fu["id"]} {fu["date"]}') + " " + num(fu.get("unpaid"), lang) if fu else "—", num(x.get("end_cash"), lang)])
    if rows:
        out.append(K.table(ti("trace", lang), [ti("value", lang), ti("status", lang), ti("first_unmet", lang), ti("end_cash", lang)], rows, numeric_from=3))
    if res.get("untested") and (res.get("domain") or {}).get("kind") == "LIST":
        out.append(f'<p data-untested-list="{e(";".join(str(v) for v in res["untested"]))}">{e(ti("dom_not", lang))}{_frtypo.colon(lang)} {e((" ; " if lang == "fr" else ", ").join(num(str(v), lang) for v in res["untested"]))}</p>')
    elif res.get("untested"):
        out.append(f'<p data-untested="{e(res["untested"][0])}-{e(res["untested"][1])}">{e(ti("untested", lang))}{_frtypo.colon(lang)} {num(str(res["untested"][0]), lang)} – {num(str(res["untested"][1]), lang)}</p>')
    if plan is not None and b and o != "INVALID_CANDIDATE":
        out.append(explain_html(lang, res, plan))
    out.append(f'<p class="c">{e(ti("late", lang))}</p>')
    out.append(save_form)
    tech_ = {k: res.get(k) for k in ("schema", "variable", "target", "predicate", "domain", "cap", "forward_runs", "plan_digest", "source_state_digest", "reason", "limits")}
    out.append(f'<details><summary>{e(ti("tech", lang))}</summary><pre>{e(json.dumps(tech_, indent=1, ensure_ascii=False))}</pre></details></section>')
    return "".join(out)


def _pair_html(desk, lang, q, csrf, pid, record, plan, rcs, run):
    from v9.delta import citectx as CX, finverse as FI
    def tr(en, fr):
        return fr if lang == "fr" else en

    section = tr("Test two receipts together", "Tester deux encaissements ensemble")
    intro = tr("Choose two unrestricted assumptions. Enter whole amounts separated by semicolons. Up to 64 pairs. All other inputs stay fixed. Nothing is saved.",
               "Choisissez deux hypothèses sans restriction. Séparez les montants entiers par des points-virgules. Maximum de 64 paires. Les autres données restent fixes. Rien ne sera enregistré.")
    fields = V.hid("pid", pid) + V.hid("plan", record["id"]) + V.hid("rev", str(record["revision"]))
    for n, (side, key) in enumerate((("left", "xs"), ("right", "ys")), 1):
        selected = q1(q, side) or rcs[n-1]
        options = "".join(f'<option value="{K.esc_exact(i)}"{" selected" if i == selected else ""}>{e(i)}</option>' for i in rcs)
        fields += (f'<label>{tr("Receipt", "Encaissement")} {n}<select name="{side}">{options}</select></label>'
                   f'<label>{tr("Amounts", "Montants")} {n} ({e(plan["money_unit"])})'
                   f'<input required autocomplete="off" name="{key}" value="{K.esc_exact(q1(q,key))}" maxlength="512"></label>')
    form = V.fm("/project/funding/inverse/pair", lang, fields, csrf, button=tr("Test combinations", "Tester les combinaisons"))
    start = f'<section data-pair-test="1"><h2>{e(section)}</h2><p>{e(intro)}</p>{form}'
    if not run:
        return start + "</section>"
    try:
        if q1(q, "rev") != str(record["revision"]):
            raise DeltaRefusal("PAIR_STALE", "changed")
        ans = FI.paired_receipts(plan, q1(q,"left"), q1(q,"right"), q1(q,"xs"), q1(q,"ys"),
                                 context_states=CX.plan_context_states(desk, plan), lang=lang)
    except DeltaRefusal as exc:
        msg = {
          "PAIR_STALE": tr("The plan changed. Review the latest revision before retrying.", "Le plan a changé. Vérifiez la dernière version avant de réessayer."),
          "PAIR_SAME": tr("Select two different receipts.", "Sélectionnez deux encaissements distincts."),
          "PAIR_SOURCE": tr("Review the linked sources first.", "Vérifiez d’abord les sources liées."),
          "PAIR_RECEIPT": tr("Both receipts must be dated, unrestricted assumptions in the same entity and unit.", "Les deux encaissements doivent être des hypothèses datées sans restriction, de la même entité et dans la même unité."),
          "PAIR_LIMIT": tr("Reduce the lists to 64 pairs or fewer.", "Réduisez les listes à 64 paires ou moins."),
          "INVERSE_DOMAIN": tr("Use whole nonnegative amounts separated by semicolons.", "Séparez les montants entiers non négatifs par des points-virgules.")
        }.get(exc.code, tr("Check the plan inputs and try again.", "Vérifiez les données du plan et réessayez."))
        return start + f'<p role="alert">{e(msg)}</p></section>'
    states = {"PAID":tr("All paid on time", "Tout est payé à temps"), "SHORT":tr("Payment missed", "Paiement manqué"),
              "UNDECIDED":tr("Undecided", "Indéterminé")}
    if not ans["complete"]:
        summary = tr("Some results are undecided. No minimum is established.", "Certains résultats sont indéterminés. Aucun minimum établi.")
    elif ans["minimum"] is None:
        summary = tr("No tested pair covers every listed payment on time.", "Aucune paire testée ne couvre tous les paiements indiqués à temps.")
    else:
        summary = tr("Lowest combined receipts among tested pairs covering every listed payment on time",
                     "Total minimal parmi les paires testées qui couvrent tous les paiements indiqués à temps") + f' — {ans["minimum"]} {ans["unit"]}'
    cols = [e(ans["left"]), e(ans["right"]), "Total", tr("Result","Résultat")]
    rows = [[str(r["left"]), str(r["right"]), str(r["total"]), states[r["state"]]] for r in ans["rows"]]
    return start + f'<p data-pairs="{len(rows)}">{e(summary)}</p>' + _pair_analysis_html(ans, lang) + K.table(section, cols, rows, numeric_from=4) + "</section>"


def _pair_analysis_html(ans, lang):
    """R03-52 xd (LIM-28): what the two-receipt grid tested and what it can claim (ties, separate groups, higher-is-not-better witnesses,
    the bounded check between the listed amounts). Never a lowest total over all amounts."""
    a = ans.get("analysis")
    if not a:
        return ""
    fr = lang == "fr"; L_, R_ = ans["left"], ans["right"]; tl, tr_ = a["tested"]["left"], a["tested"]["right"]; f = a["refine"]
    pr = lambda x, y: (f"{L_} {x} avec {R_} {y}" if fr else f"{L_} {x} with {R_} {y}")  # noqa: E731
    out = [("Testé\u00a0: {nl} montants de {l} de {l0} à {l1} et {nr} montants de {r} de {r0} à {r1} ({n} paires, montants entiers)." if fr else
            "Tested: {nl} amounts of {l} from {l0} to {l1} and {nr} amounts of {r} from {r0} to {r1} ({n} pairs, whole amounts).").format(
            nl=tl["count"], l=L_, l0=tl["low"], l1=tl["high"], nr=tr_["count"], r=R_, r0=tr_["low"], r1=tr_["high"], n=a["tested"]["pairs"])]
    if len(a["ties"]) > 1:
        out.append(("Aussi bas\u00a0: " if fr else "Equally low: ") + ("\u00a0; " if fr else "; ").join(pr(t["left"], t["right"]) for t in a["ties"]) + ".")
    if len(a["regions"]) > 1:
        out.append((f"Les paires qui couvrent tous les paiements forment {len(a['regions'])} groupes séparés dans la grille testée (ils peuvent se rejoindre par des montants non testés)." if fr else
                    f"The pairs covering every payment form {len(a['regions'])} separate groups in the tested grid (they may join through amounts that were not tested)."))
    if a["non_monotone"]:
        w = a["non_monotone"][0]
        out.append((f"Plus n’est pas toujours mieux ici\u00a0: {pr(*w['covers'])} couvre tous les paiements, mais {pr(*w['fails'])}, sans montant plus bas, ne les couvre pas." if fr else
                    f"More is not always better here: {pr(*w['covers'])} covers every payment, but {pr(*w['fails'])}, with no lower amount, does not."))
    st, ce, low = f["status"], f.get("counterexample"), ans["minimum"] is not None
    if st == "COUNTEREXAMPLE_FOUND":
        out.append((f"Entre les montants listés, {pr(ce['left'], ce['right'])} (total {ce['total']} {ans['unit']}) couvre aussi tous les paiements" + (", sous le plus bas total testé." if low else ".") +
                    " Les montants listés sont trop espacés\u00a0: " + ("le total minimal n’est pas établi." if low else "il n’est pas établi qu’aucune paire ne convient.")) if fr else
                   (f"Between the listed amounts, {pr(ce['left'], ce['right'])} (total {ce['total']} {ans['unit']}) also covers every payment" + (", below the lowest tested total." if low else ".") +
                    " The listed amounts are too coarse: " + ("the lowest total is not established." if low else "it is not established that no pair works.")))
    elif st == "PROVEN":
        out.append(("Toutes les paires de montants entiers dans les plages testées ont été vérifiées" + (" (celles au total plus bas)\u00a0: le total minimal est établi pour les montants entiers dans les plages testées seulement." if low else "\u00a0: aucune ne couvre tous les paiements dans ces plages.")) if fr else
                   ("Every whole-amount pair within the tested ranges was checked" + (" (those with a lower total): the lowest total is established for whole amounts within the tested ranges only." if low else ": none covers every payment within these ranges.")))
    elif st == "NOT_EXHAUSTED":
        out.append((f"{f['candidates']} paires de montants entiers non testées dans les plages testées" + (" ont un total plus bas" if low else "") + f"\u00a0; {f['evaluated']} ont été vérifiées (totaux les plus proches d’abord) sans en trouver une qui couvre tous les paiements"
                    + (f" ({f['undecided']} indéterminées)" if f.get("undecided") else "") + ". Les autres n’ont pas été évaluées." ) if fr else
                   (f"{f['candidates']} untested whole-amount pairs within the tested ranges" + (" have a lower total" if low else "") + f"; {f['evaluated']} were checked (closest totals first) and none covers every payment"
                    + (f" ({f['undecided']} undecided)" if f.get("undecided") else "") + ". The others were not evaluated."))
    out.append("Les montants hors des plages testées n’ont pas été évalués\u00a0; aucun total minimal sur tous les montants n’est revendiqué." if fr else
               "Amounts outside the tested ranges were not evaluated; no lowest total over all amounts is claimed.")
    return f'<div data-pair-refine="{e(st)}" data-pair-claim="{e(a["claim"])}">' + "".join(f"<p>{e(x)}</p>" for x in out) + "</div>"


def v_inverse(desk, lang, q, csrf, flash=None, *, paired=False):
    from v9.delta import citectx as CX, finverse as FI
    rec = V._pid(desk, q); pid = rec["id"]; st = R.ResearchStore(desk.root); plan_id = q1(q, "plan")
    out = [f'<h1>{e(ti("h", lang))}</h1><p>{e(ti("lead", lang))}</p>', _nav(lang, pid, plan_id)]
    plans = _plans(desk, pid)
    out.append(V.fm("/project/funding/inverse", lang, V.hid("pid", pid) + f'<label>{e(t("plans", lang))}<select name="plan">' + "".join(f'<option value="{K.esc_exact(r_["id"])}"{" selected" if r_["id"] == plan_id else ""}>{e(r_["name"])}</option>' for r_ in plans) + "</select></label>", csrf, button=t("start", lang), method="get"))
    if plan_id:
        r_ = next((r for r in plans if r["id"] == plan_id), None)
        if r_ is None:
            raise DeltaRefusal("FUNDING_PLAN", "choose a current plan from this project")
        b = F.plan_body(r_); rcs = [x["id"] for x in b.get("receipts") or []]; obs = [o["id"] for o in b.get("obligations") or []]
        if not rcs:
            out.append(f'<p>{e(ti("none", lang))}</p>')
        else:
            if len(rcs) >= 2:
                out.append(_pair_html(desk, lang, q, csrf, pid, r_, b, rcs, paired))
            elif paired:
                out.append('<p role="alert">' + ("Deux encaissements requis." if lang == "fr" else "Two receipts required.") + "</p>")
            rc, tgt, lo, hi, cap, vals, stp = q1(q, "rcpt"), q1(q, "fpt"), q1(q, "lo"), q1(q, "hi"), q1(q, "cap"), q1(q, "vals"), q1(q, "stp")
            if stp.strip() and lang == "fr":                                  # R03-37 W02: a decimal comma is read only when a step is stated
                lo, hi, stp = (v_.strip().replace(",", ".") for v_ in (lo, hi, stp))
            sel = lambda name, opts, cur, blank=None: f'<select name="{name}">' + (f'<option value="">{e(blank)}</option>' if blank else "") + "".join(f'<option value="{K.esc_exact(o)}"{" selected" if o == cur else ""}>{e(o)}</option>' for o in opts) + "</select>"
            body = (V.hid("pid", pid) + V.hid("plan", plan_id) + V.hid("go", "1") + f'<label>{e(ti("receipt", lang))}{sel("rcpt", rcs, rc)}</label>'
                    + f'<label>{e(t("target", lang))}{sel("fpt", obs, tgt, t("all_listed", lang))}</label>'
                    + "".join(f'<label>{e(ti(k, lang))}<input name="{k}" value="{K.esc_exact(v)}" inputmode="numeric" autocomplete="off" maxlength="12"></label>' for k, v in (("lo", lo), ("hi", hi)))
                    + f'<label>{e("Pas permis (facultatif, au moins 0,01 unité de monnaie ; vide = 1)" if lang == "fr" else "Permitted step (optional, at least 0.01 of one unit of currency; blank = 1)")}<input name="stp" value="{K.esc_exact(stp)}" inputmode="decimal" autocomplete="off" maxlength="20"></label>'
                    + f'<label>{e(ti("vals", lang))}<input name="vals" value="{K.esc_exact(vals)}" autocomplete="off" maxlength="12000" data-listed-domain="1"></label>'
                    + f'<label>{e(ti("cap", lang))}<input name="cap" value="{K.esc_exact(cap)}" inputmode="numeric" autocomplete="off" maxlength="12"></label>'
                    + f'<button name="dv" value="1" type="submit">{e(ti("dv", lang))}</button>')
            out.append(V.fm("/project/funding/inverse", lang, body, csrf, button=ti("go", lang), method="prg"))   # R03-52 xj (XJ-PRG-01)
            if q1(q, "go") and q1(q, "dv"):                                  # R03-28 W02 b: canonical domain and cap before anything runs
                try:
                    if vals.strip():
                        if lo.strip() or hi.strip():
                            raise DeltaRefusal("INVERSE_DOMAIN", "give either a range (lower and upper bound) or a list of values, not both")
                        dom = FI.canonical_domain(vals, lang); FI._int(cap, "evaluation cap")
                    else:
                        FI._int(cap, "evaluation cap")
                        if stp.strip() not in ("", "1"):
                            dom = FI.step_domain(b, lo, hi, stp)
                        else:
                            L_, U_ = FI._int(lo, "lower bound"), FI._int(hi, "upper bound"); dom = {"lower": L_, "upper": U_, "size": max(0, U_ - L_ + 1)}
                    go_ = (V.hid("pid", pid) + V.hid("plan", plan_id) + V.hid("go", "1") + V.hid("rcpt", rc) + V.hid("fpt", tgt) + V.hid("lo", lo) + V.hid("hi", hi) + V.hid("cap", cap)
                           + V.hid("vals", vals) + V.hid("stp", stp))
                    out.append(domain_html(lang, dom, cap) + V.fm("/project/funding/inverse", lang, go_, csrf, button=ti("dom_go", lang), method="prg"))   # R03-52 xj (XJ-PRG-01)
                except DeltaRefusal as exc:
                    out.append(f'<p class="flash" role="alert" data-invalid-reason="INVALID_DOMAIN">{e(ti("INVALID_DOMAIN", lang))}{e(chr(160) + ":" if lang == "fr" else ":")} {e(K.refusal_line(exc, lang) if lang == "fr" else str(exc))} — {e("rien n’a été calculé" if lang == "fr" else "nothing was computed")}</p>')
            elif q1(q, "go"):
                ctx = CX.plan_context_states(desk, b)
                res = FI.inverse(b, rc, lo, hi, cap, target=tgt or None, context_states=ctx, values=vals if vals.strip() else None, lang=lang, step=stp)
                save = ""
                if res["outcome"] == "THRESHOLD_FOUND":
                    ref = {"id": r_["id"], "revision": r_["revision"]}; wp = FI.draft_plan(b, ref, res)
                    save = (f'<form method="post" action="{e(K.href("/project/funding/inverse/save", lang, {}))}">{V.hid("csrf", csrf)}{V.hid("pid", pid)}{V.hid("plan", plan_id)}{V.hid("rev", str(r_["revision"]))}'
                            f'{V.hid("rcpt", rc)}{V.hid("fpt", tgt)}{V.hid("lo", lo)}{V.hid("hi", hi)}{V.hid("cap", cap)}{V.hid("vals", vals)}{V.hid("stp", stp)}{V.hid("x", res["threshold"])}{V.hid("itok", FI.token(ref, res))}{V.hid("token", F.preview(wp)["token"])}<button>{e(ti("save", lang))}</button></form>')
                out.append(inverse_html(lang, res, save_form=save, plan=b) + refine_html(lang, res, {"pid": pid, "plan": plan_id, "rcpt": rc, "fpt": tgt, "cap": cap}, b))
    nav = {k:v for k,v in q.items() if k in ("pid","plan")} if paired else q
    return shell(lang, ti("h", lang), "".join(out) + _back(lang, pid), nav, flash=flash)

# R03-43 xl: French typography (’ and U+00A0 before ; : ! ?) of this module's French display tables; keys, codes and stored records unchanged
from v9.delta import frtypo as _frtypo  # noqa: E402
# R03-44 yc (XR-D02, IR43-S6-03): read-time words (EN/FR); codes unchanged
WORDS["en"].update({"TRANSFER_SOURCE_NOT_DECLARED": "a transfer's source account is not declared with the permitted uses it states (read now; the transfer was not computed as stated)",
                    "claim_read_time": "Read now: the recorded result stated coverage, but a reason found when reading it withholds that statement. The recorded result is unchanged.",
                    "state_read_scope": "the day is paid in full in another tested order (recorded label: {rec})"})
WORDS["fr"].update({"TRANSFER_SOURCE_NOT_DECLARED": "le compte source d'un transfert n'est pas déclaré avec les usages permis indiqués (lu maintenant ; le transfert n'a pas été calculé tel qu'indiqué)",
                    "claim_read_time": "Lu maintenant : le résultat enregistré affirmait la couverture, mais une raison constatée à la lecture retient cet énoncé. Le résultat enregistré est inchangé.",
                    "state_read_scope": "le jour est payé en totalité dans un autre ordre testé (mention enregistrée : {rec})"})
_frtypo.fr_tables(T, WORDS, CITED, LIMITS_TXT, INV, INVX)
_frtypo.fr_values(REFUSALS_FR, CITED_FR)
