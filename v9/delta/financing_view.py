"""Browser pages for financing alternatives (V10 R03-14). Entered from a saved project ("Financing alternatives" / "Options de financement").
Plain language first; state codes and digests under Technical details. Every page is draft research: previewing and cancelling write
nothing; saving writes a new draft version; nothing reviews a fact, approves a workbook or recommends a transaction.
No script: forms and links only. Project, version, alternative, comparison and language stay in the URL."""
from __future__ import annotations

import json
import urllib.parse

from v9.delta import ctxbind as CB, desk as K, financing as F, gates as G, paycal as PC, project_view as V, research as R, research_brief as RB, rproject as P, support as SP
from decimal import Decimal as D

from v9.delta.contracts import DeltaRefusal

e = K.esc
X = {"en": {"fin": "Financing alternatives", "lead": "Enter or inspect draft financing terms, run them on a dated payment calendar, compare cash and share consequences, and open the evidence. Every term shows whether it comes from a source, is a hypothetical input, or is unknown. Nothing here is a recommendation to borrow, issue or trade.",
            "alts": "Alternatives in this project", "none": "No financing alternative yet.", "new": "Start a new alternative", "kind": "Kind", "start": "Open the term form", "label": "Name", "mu": "Money unit", "su": "Share unit",
            "terms": "Terms", "field": "Term", "value": "Value", "unit": "Unit", "origin": "Origin", "ref": "Source reference (for a source term)", "preview": "Preview (nothing is saved)", "save": "Save as a draft", "cancel": "Cancel",
            "prev_h": "Preview: nothing is saved yet", "outputs": "What these terms give", "missing": "Missing terms", "blocks": "blocks", "events": "Events these terms add to a calendar", "date": "Date", "amount": "Amount", "account": "Account or use",
            "shares": "Share effect", "unsupported": "Not modeled here", "need": "missing term or capability", "gate": "Prerequisites (AND/OR of named conditions)", "conds": "Condition states (name=TRUE, FALSE or UNKNOWN; comma-separated)", "feats": "Features of the instrument that this workbench does not model",
            "versions": "Versions", "edit": "Edit (saves a new version)", "run": "Run on a payment calendar", "cal": "Calendar", "run_btn": "Preview the run (nothing is saved)", "branches": "Tested branches of the unknown prerequisites", "assign": "Assumed states", "result": "Result", "first": "First unmet date", "due": "due", "short": "short",
            "incl": "Receipts included", "excl": "Receipts excluded, and why", "late": "Late receipts (after the failed payment; they do not cure it)", "after_h": "After the question's horizon (not run)", "compare": "Compare alternatives", "trace": "Explain a failed payment", "recovery": "Smallest tested recovery sets", "brief": "Financing brief", "links": "Fund links", "map": "Dependency map", "import": "Import a term sheet (preview)",
            "context": "Source context of a cell", "support": "Support packets", "back": "Back to the project", "back_fin": "Back to financing alternatives", "tech": "Technical details", "hyp": "hypothetical", "src": "source", "unk": "unknown",
            "not_a_decision": "Draft only. Nothing here reviews a fact, adopts a source, approves anything or recommends a transaction.", "deriv": "How the numbers are derived (exact values and display rule)", "diff": "Changes from the previous version",
            "cmp_h": "Compare on one basis", "pick_cal": "Calendar (the baseline)", "pick_alts": "Alternatives (up to four)", "cmp_btn": "Compare (nothing is saved)", "cash": "Cash", "own": "Shares and ownership", "basis": "Basis", "mismatch": "Different basis: no difference is calculated", "no_diff": "No difference is calculated because the bases differ.",
            "status": "Outcome", "after_pay": "Eligible cash after", "headroom": "Lowest eligible cash after a payment", "final": "Cash at the end (funded)", "arith": "Arithmetic end balance", "fees": "Fees", "obl": "Cash obligations it adds", "new_sh": "New shares (millions)", "post_sh": "Shares after (millions)", "kept": "Existing holders' share of the modeled count", "newfrac": "New shares' share of the count",
            "terms_src": "Terms from a source", "terms_hyp": "Hypothetical terms", "terms_unk": "Unknown terms", "blank": "blank because", "save_cmp": "Save this comparison as a draft", "cmp_name": "Comparison name", "company": "Company listing it concerns (optional, for fund links)",
            "cur": "Current: its pinned calendar and alternatives are the latest versions.", "stale": "Stale: a dependency has a newer version. This saved comparison is kept as it was.", "replay": "Replayed from its pinned inputs", "saved_cmps": "Saved comparisons", "claims_not": "Not given: a best option, a discount rate, a probability, a share-price forecast or a fairness assessment. Ownership ratios are not investment returns.",
            "tr_h": "The decisive payment", "obligation": "Obligation", "paid": "Paid", "elig": "Eligible accounts before it", "excluded": "Balances that could not pay it", "why": "Why", "later": "Amounts after this payment (not used)", "aggregate": "All cash before it (arithmetic only)", "input": "Input digest",
            "rec_h": "Recovery among the listed options", "target": "Target payment", "whole": "the whole horizon", "options": "Options to consider", "rec_btn": "Search (nothing is saved)", "smallest": "Smallest tested sets that meet the target", "rows": "Every tested set", "infeasible": "cannot happen together", "restores": "also restores the whole horizon", "not_restores": "the target is met but a later payment still fails", "witness": "Save this set as a witness draft", "universe": "Search universe", "excluded_opts": "Excluded from the search",
            "w_saved": "Witness drafts", "w_replay": "Replay", "reproduced": "reproduced", "not_reproduced": "not reproduced", "joint": "Neither change alone meets the target; together they do.",
            "b_h": "Financing brief", "b_save": "Save this brief version", "b_exp": "Download the print-friendly brief", "b_json": "Download the brief data (JSON)", "parity": "English and French values agree", "b_versions": "Saved brief versions", "b_diff": "Compared with the previous brief",
            "l_h": "Fund rows that name this company", "l_none": "No dated fund row names this company listing.", "fund": "Fund", "basisc": "Basis", "snapshot": "Snapshot", "line": "Line", "weight": "Weight (%)", "link": "Link", "coverage": "Table coverage", "cond": "Modeled company condition (from the saved comparison)",
            "m_h": "Dependency map", "m_from": "From", "m_to": "To", "m_why": "Why this edge exists",
            "i_h": "Import a term sheet", "i_lead": "A local JSON or CSV template for the four kinds. Every interpreted field is shown; nothing is executed or saved until you save the drafts.", "i_fmt": "Format", "i_text": "Template text", "i_btn": "Preview the import", "i_save": "Save these as draft alternatives", "i_prob": "Refused: nothing was saved",
            "c_h": "Source context of one cell", "c_lead": "Choose a cell of an archived document. The proposal reads only that table, its headers, the cell's own filer tag and the text directly above the table. Unknown stays unknown; contradicting readings stay a conflict.", "c_doc": "Document (content hash)", "c_t": "Table", "c_r": "Row", "c_c": "Column", "c_btn": "Propose the context (nothing is saved)",
            "c_fields": "Context fields", "c_state": "State", "c_cands": "Where it comes from", "c_choose": "Choose among stated alternatives", "c_assume": "Your own assumption (shown as yours)", "c_map": "Explicit entity mapping (tag identifier=named entity)", "c_save": "Save the binding as a draft", "c_check": "Check a request against this binding", "c_req_ent": "Requested entity", "c_cons": "Consolidated or entity-specific", "c_req_cur": "Requested currency", "c_req_per": "Point or period", "c_req_end": "Date (end)", "c_req_start": "Period start (optional)", "c_req_bucket": "Payment bucket (optional)", "c_req_val": "Stored value (optional)", "c_req_unit": "Stored unit, e.g. USD_million (optional)", "c_req_quote": "Quotation of the row (optional)", "c_chk_btn": "Check (nothing is saved)", "c_saved": "Saved bindings", "c_json": "Download the check (JSON)",
            "s_h": "Support packets", "s_lead": "A packet shows the archived passage, the proposed metadata beside the previous metadata, what depends on it and what stays blocked. Source research is kept apart from owner choices; nothing is applied.", "s_from": "Term of a saved alternative", "s_val": "Proposed value", "s_quote": "Quotation from the document", "s_btn": "Preview the packet", "s_save": "Save the packet as a draft", "s_saved": "Saved packets"},
     "fr": {"fin": "Options de financement", "lead": "Saisissez ou examinez des modalités de financement provisoires, appliquez-les à un calendrier de paiements daté, comparez leurs conséquences sur la trésorerie et les actions, et ouvrez les éléments de preuve. Chaque modalité indique si elle vient d'une source, si elle est hypothétique ou inconnue. Rien ici n'est une recommandation d'emprunter, d'émettre ou de négocier.",
            "alts": "Options de ce projet", "none": "Aucune option de financement.", "new": "Commencer une nouvelle option", "kind": "Type", "start": "Ouvrir le formulaire", "label": "Nom", "mu": "Unité monétaire", "su": "Unité d'actions",
            "terms": "Modalités", "field": "Modalité", "value": "Valeur", "unit": "Unité", "origin": "Origine", "ref": "Référence source (pour une modalité sourcée)", "preview": "Aperçu (rien n'est enregistré)", "save": "Enregistrer comme provisoire", "cancel": "Annuler",
            "prev_h": "Aperçu : rien n'est encore enregistré", "outputs": "Ce que donnent ces modalités", "missing": "Modalités manquantes", "blocks": "bloque", "events": "Événements ajoutés au calendrier", "date": "Date", "amount": "Montant", "account": "Compte ou usage",
            "shares": "Effet sur les actions", "unsupported": "Non modélisé ici", "need": "modalité ou capacité manquante", "gate": "Conditions préalables (ET/OU de conditions nommées)", "conds": "États des conditions (nom=TRUE, FALSE ou UNKNOWN ; séparés par des virgules)", "feats": "Caractéristiques de l'instrument que cet outil ne modélise pas",
            "versions": "Versions", "edit": "Modifier (enregistre une nouvelle version)", "run": "Appliquer à un calendrier de paiements", "cal": "Calendrier", "run_btn": "Aperçu de l'exécution (rien n'est enregistré)", "branches": "Branches testées des conditions inconnues", "assign": "États supposés", "result": "Résultat", "first": "Première date non couverte", "due": "dus", "short": "manque",
            "incl": "Encaissements inclus", "excl": "Encaissements exclus, et pourquoi", "late": "Encaissements tardifs (après le paiement manqué ; ils ne le couvrent pas)", "after_h": "Après l'horizon de la question (non exécuté)", "compare": "Comparer les options", "trace": "Expliquer un paiement non couvert", "recovery": "Plus petits ensembles de redressement testés", "brief": "Note de financement", "links": "Liens avec des fonds", "map": "Carte des dépendances", "import": "Importer une fiche de modalités (aperçu)",
            "context": "Contexte source d'une cellule", "support": "Dossiers d'appui", "back": "Retour au projet", "back_fin": "Retour aux options de financement", "tech": "Détails techniques", "hyp": "hypothétique", "src": "source", "unk": "inconnu",
            "not_a_decision": "Provisoire uniquement. Rien ici ne valide un fait, n'adopte une source, n'approuve quoi que ce soit ni ne recommande une opération.", "deriv": "Comment les chiffres sont obtenus (valeurs exactes et règle d'affichage)", "diff": "Changements depuis la version précédente",
            "cmp_h": "Comparer sur une même base", "pick_cal": "Calendrier (le scénario de base)", "pick_alts": "Options (quatre au plus)", "cmp_btn": "Comparer (rien n'est enregistré)", "cash": "Trésorerie", "own": "Actions et détention", "basis": "Base", "mismatch": "Base différente : aucun écart n'est calculé", "no_diff": "Aucun écart n'est calculé, car les bases diffèrent.",
            "status": "Résultat", "after_pay": "Trésorerie admissible après", "headroom": "Plus faible trésorerie admissible après un paiement", "final": "Trésorerie en fin de période (financée)", "arith": "Solde arithmétique final", "fees": "Frais", "obl": "Obligations de trésorerie ajoutées", "new_sh": "Actions nouvelles (millions)", "post_sh": "Actions après (millions)", "kept": "Part des porteurs existants dans le nombre modélisé", "newfrac": "Part des actions nouvelles",
            "terms_src": "Modalités sourcées", "terms_hyp": "Modalités hypothétiques", "terms_unk": "Modalités inconnues", "blank": "vide car", "save_cmp": "Enregistrer cette comparaison comme provisoire", "cmp_name": "Nom de la comparaison", "company": "Titre de la société concernée (facultatif, pour les liens avec des fonds)",
            "cur": "À jour : son calendrier et ses options épinglés sont les dernières versions.", "stale": "Périmée : une dépendance a une version plus récente. Cette comparaison est conservée telle quelle.", "replay": "Rejouée à partir de ses données épinglées", "saved_cmps": "Comparaisons enregistrées", "claims_not": "Non donné : une meilleure option, un taux d'actualisation, une probabilité, une prévision de cours ou une évaluation d'équité. Les ratios de détention ne sont pas des rendements.",
            "tr_h": "Le paiement déterminant", "obligation": "Obligation", "paid": "Payé", "elig": "Comptes admissibles avant ce paiement", "excluded": "Soldes qui ne pouvaient pas le payer", "why": "Pourquoi", "later": "Montants postérieurs à ce paiement (non utilisés)", "aggregate": "Trésorerie totale avant (arithmétique seulement)", "input": "Empreinte des données",
            "rec_h": "Redressement parmi les options listées", "target": "Paiement visé", "whole": "tout l'horizon", "options": "Options à considérer", "rec_btn": "Rechercher (rien n'est enregistré)", "smallest": "Plus petits ensembles testés qui couvrent la cible", "rows": "Chaque ensemble testé", "infeasible": "ne peuvent pas coexister", "restores": "rétablit aussi tout l'horizon", "not_restores": "la cible est couverte mais un paiement ultérieur échoue encore", "witness": "Enregistrer cet ensemble comme témoin provisoire", "universe": "Univers de recherche", "excluded_opts": "Exclues de la recherche",
            "w_saved": "Témoins provisoires", "w_replay": "Rejouer", "reproduced": "reproduit", "not_reproduced": "non reproduit", "joint": "Aucun changement seul ne couvre la cible ; ensemble, oui.",
            "b_h": "Note de financement", "b_save": "Enregistrer cette version de la note", "b_exp": "Télécharger la note imprimable", "b_json": "Télécharger les données de la note (JSON)", "parity": "Les valeurs anglaises et françaises concordent", "b_versions": "Versions enregistrées de la note", "b_diff": "Comparée à la note précédente",
            "l_h": "Lignes de fonds qui désignent cette société", "l_none": "Aucune ligne datée de fonds ne désigne ce titre.", "fund": "Fonds", "basisc": "Base", "snapshot": "Date", "line": "Ligne", "weight": "Poids (%)", "link": "Lien", "coverage": "Couverture du tableau", "cond": "Situation modélisée de la société (comparaison enregistrée)",
            "m_h": "Carte des dépendances", "m_from": "De", "m_to": "Vers", "m_why": "Raison de ce lien",
            "i_h": "Importer une fiche de modalités", "i_lead": "Un modèle local JSON ou CSV pour les quatre types. Chaque champ interprété est affiché ; rien n'est exécuté ni enregistré avant que vous enregistriez les options.", "i_fmt": "Format", "i_text": "Texte du modèle", "i_btn": "Aperçu de l'import", "i_save": "Enregistrer comme options provisoires", "i_prob": "Refusé : rien n'a été enregistré",
            "c_h": "Contexte source d'une cellule", "c_lead": "Choisissez une cellule d'un document archivé. La proposition ne lit que ce tableau, ses en-têtes, la balise de la cellule et le texte juste au-dessus du tableau. L'inconnu reste inconnu ; des lectures contradictoires restent un conflit.", "c_doc": "Document (empreinte)", "c_t": "Tableau", "c_r": "Ligne", "c_c": "Colonne", "c_btn": "Proposer le contexte (rien n'est enregistré)",
            "c_fields": "Champs de contexte", "c_state": "État", "c_cands": "Provenance", "c_choose": "Choisir parmi les variantes indiquées", "c_assume": "Votre propre hypothèse (présentée comme telle)", "c_map": "Correspondance explicite d'entité (identifiant=entité nommée)", "c_save": "Enregistrer le contexte comme provisoire", "c_check": "Vérifier une demande avec ce contexte", "c_req_ent": "Entité demandée", "c_cons": "Consolidé ou propre à une entité", "c_req_cur": "Devise demandée", "c_req_per": "Date ponctuelle ou période", "c_req_end": "Date (fin)", "c_req_start": "Début de période (facultatif)", "c_req_bucket": "Tranche de paiement (facultatif)", "c_req_val": "Valeur enregistrée (facultatif)", "c_req_unit": "Unité enregistrée, ex. USD_million (facultatif)", "c_req_quote": "Citation de la ligne (facultatif)", "c_chk_btn": "Vérifier (rien n'est enregistré)", "c_saved": "Contextes enregistrés", "c_json": "Télécharger la vérification (JSON)",
            "s_h": "Dossiers d'appui", "s_lead": "Un dossier montre le passage archivé, les métadonnées proposées à côté des précédentes, ce qui en dépend et ce qui reste bloqué. La recherche documentaire est séparée des choix du propriétaire ; rien n'est appliqué.", "s_from": "Modalité d'une option enregistrée", "s_val": "Valeur proposée", "s_quote": "Citation du document", "s_btn": "Aperçu du dossier", "s_save": "Enregistrer le dossier comme provisoire", "s_saved": "Dossiers enregistrés"}}
KINDS = {"en": {"DEBT": "Cash debt draw and repayment", "EQUITY": "Equity issue", "REDEMPTION": "Cash redemption of an existing convertible", "CONVERSION": "Conversion of that convertible into shares"},
         "fr": {"DEBT": "Tirage de dette et remboursement", "EQUITY": "Émission d'actions", "REDEMPTION": "Remboursement en espèces d'une convertible existante", "CONVERSION": "Conversion de cette convertible en actions"}}
STATUS = {"en": {"HOLDS": "every payment in the horizon is met", "FAILS": "a payment is not met", "CONDITIONAL": "depends on an unknown prerequisite or date", "DEPENDS_ON_SAME_DAY_ORDER": "depends on the order of same-day payments", "INCOMPLETE": "the tested branches are incomplete", "UNSUPPORTED_FEATURE": "uses a feature not modeled here", "INFEASIBLE": "cannot happen together"},
          "fr": {"HOLDS": "chaque paiement de l'horizon est couvert", "FAILS": "un paiement n'est pas couvert", "CONDITIONAL": "dépend d'une condition ou d'une date inconnue", "DEPENDS_ON_SAME_DAY_ORDER": "dépend de l'ordre des paiements du même jour", "INCOMPLETE": "les branches testées sont incomplètes", "UNSUPPORTED_FEATURE": "utilise une caractéristique non modélisée", "INFEASIBLE": "ne peuvent pas coexister"}}
REASONS = {"en": {"PREREQUISITE_FALSE": "a prerequisite is false in this branch", "PREREQUISITE_UNKNOWN": "a prerequisite is unknown", "AVAILABILITY_DATE_UNKNOWN": "its availability date is unknown, so it is not shown to arrive in time", "RECEIPT_TERMS_INCOMPLETE": "its terms are incomplete", "AFTER_HORIZON": "it arrives after the horizon",
                  "USE_NOT_ALLOWED": "this account may not pay this use", "EXCLUSIVE_BRANCHES": "both would retire the same principal", "SHARED_CAPACITY_EXCEEDED": "together they exceed one facility's remaining capacity", "CAPACITY_NOT_STATED": "the facility's remaining capacity is not stated", "SHARE_AUTHORIZATION_EXCEEDED": "the new shares exceed the stated authorization",
                  "CONDITIONAL_OPTION_NOT_SEARCHED": "its prerequisites are not all true", "INCOMPLETE_OR_UNSUPPORTED": "its terms are incomplete or not modeled", "SAME_FUNDING_AS": "the same funding as another listed option"},
           "fr": {"PREREQUISITE_FALSE": "une condition préalable est fausse dans cette branche", "PREREQUISITE_UNKNOWN": "une condition préalable est inconnue", "AVAILABILITY_DATE_UNKNOWN": "sa date de disponibilité est inconnue ; rien ne montre qu'il arrive à temps", "RECEIPT_TERMS_INCOMPLETE": "ses modalités sont incomplètes", "AFTER_HORIZON": "il arrive après l'horizon",
                  "USE_NOT_ALLOWED": "ce compte ne peut pas payer cet usage", "EXCLUSIVE_BRANCHES": "les deux retireraient le même principal", "SHARED_CAPACITY_EXCEEDED": "ensemble ils dépassent la capacité restante d'une même facilité", "CAPACITY_NOT_STATED": "la capacité restante de la facilité n'est pas indiquée", "SHARE_AUTHORIZATION_EXCEEDED": "les actions nouvelles dépassent l'autorisation indiquée",
                  "CONDITIONAL_OPTION_NOT_SEARCHED": "ses conditions préalables ne sont pas toutes vraies", "INCOMPLETE_OR_UNSUPPORTED": "ses modalités sont incomplètes ou non modélisées", "SAME_FUNDING_AS": "le même financement qu'une autre option listée"}}
LINK = {"en": {"LINKED": "linked: this listing", "SAME_ISSUER_CLASS_NOT_MAPPED": "not linked: same issuer, another listing or class not mapped", "HELD_FUND_NOT_LOOKED_THROUGH": "not linked: a held fund line, not looked through", "NO_DATED_REFERENCE_TABLE": "no dated reference table"},
        "fr": {"LINKED": "lié : ce titre", "SAME_ISSUER_CLASS_NOT_MAPPED": "non lié : même émetteur, autre titre ou catégorie non associée", "HELD_FUND_NOT_LOOKED_THROUGH": "non lié : ligne de fonds détenu, sans transparence", "NO_DATED_REFERENCE_TABLE": "aucun tableau de référence daté"}}
BASES = {"en": {"ORDINARY_HOLDINGS": "Reported holding", "SWAP_REFERENCE": "Swap reference exposure (not a holding)", "SPONSOR_LOOK_THROUGH": "Sponsor look-through", "HELD_FUND": "Held fund line"},
         "fr": {"ORDINARY_HOLDINGS": "Position déclarée", "SWAP_REFERENCE": "Exposition de référence par swap (pas une position)", "SPONSOR_LOOK_THROUGH": "Transparence du promoteur", "HELD_FUND": "Ligne de fonds détenu"}}
REFUSALS_FR = {"FIN_INPUT": "Saisie non valide. Rien n'a été enregistré.", "FIN_UNIT": "Unité non prise en charge ou différente ; rien n'est converti ni enregistré.", "FIN_UNKNOWN_TERM": "Une modalité n'est pas définie pour ce type. Rien n'a été interprété.", "FIN_EXCLUSIVE": "Ces deux options retireraient le même principal : choisissez-en une.", "FIN_ACCOUNT": "Ce compte n'existe pas dans ce calendrier. Rien n'a été exécuté.",
               "FX_UNAVAILABLE": "Devises différentes : rien n'est converti.", "FIN_LIMIT": "La limite est dépassée. Rien n'a été exécuté.", "GATE_CYCLE": "Une condition se réfère à elle-même. Rien n'a été évalué.", "GATE_UNDECLARED": "Une condition utilisée n'est pas déclarée. Rien n'a été évalué.", "GATE_LIMIT": "La structure des conditions dépasse les limites. Rien n'a été évalué.",
               "GATE_INPUT": "Expression de conditions non valide. Rien n'a été évalué.", "GATE_UNSUPPORTED": "Opérateur ou condition non pris en charge. Rien n'a été évalué.", "PREVIEW_STALE": "Cet aperçu ne correspond plus à ses données. Rien n'a été enregistré.", "FIN_WITNESS": "Cet ensemble n'a pas été testé comme réalisable ; rien n'a été enregistré.", "CONTEXT_LOCATOR": "Aucune cellule à cet emplacement. Rien n'a été proposé.",
               "CONTEXT_CHOICE": "Ce choix n'est pas l'une des variantes indiquées. Rien n'a été enregistré.", "SUPPORT_INPUT": "Ce champ n'appartient pas à cet enregistrement.", "FIN_AUTHORITY_REFUSED": "Un brouillon ne peut pas porter de champ d'autorité. Rien n'a été enregistré.", "RESEARCH_AUTHORITY_REFUSED": "Un brouillon ne peut pas porter de champ d'autorité. Rien n'a été enregistré.", "FIN_TRACE": "Ce paiement n'existe pas dans cette exécution."}


WORDS = {"en": {"STATED_CASH_EVENTS": "stated dated cash interest", "FIXED_RATE": "fixed rate", "FLOATING": "floating rate", "PRINCIPAL": "at principal", "ACCRETED": "accreted amount", "STATED_AMOUNT": "a stated amount", "ROUND_DOWN_CASH_IN_LIEU": "round down, cash in lieu", "ROUND_DOWN_NO_CASH": "round down, no cash", "UNKNOWN": "unknown",
                 "TERMS_COMPLETE": "terms complete", "INCOMPLETE_TERMS": "some terms missing", "UNSUPPORTED_FEATURE": "uses a feature not modeled here", "CONSOLIDATED": "consolidated group", "ENTITY_SPECIFIC": "one legal entity", "INSTANT": "a point in time", "DURATION": "a period",
                 "CELL_TAG": "the cell's own filer tag", "HEADER": "the column header", "LEAD_IN": "the text directly above the table", "DOCUMENT_CONVENTION": "a statement covering the whole document", "QUOTATION": "a quotation", "USER_ASSUMPTION": "your assumption", "NOT_STATED": "not stated",
                 "LOCATED": "located in the archived document", "AMBIGUOUS_OCCURRENCES": "found more than once; choose the occurrence", "QUOTATION_NOT_FOUND": "the quotation was not found", "DOCUMENT_NOT_IN_ARCHIVE": "the document is not in this desk's archive", "NO_DOCUMENT_PINNED": "no document is named", "DOCUMENT_AVAILABLE_NO_QUOTATION": "the document is available; no quotation given",
                 "SOURCE_RESEARCH": "Source research", "OWNER_POLICY": "Owner choice (not a source fact)", "SHOWN_IN_PARENTHESES": "shown in parentheses", "DASH_SHOWN": "a dash (no value)", "TAG_NEGATED": "negated by the filer's tag",
                 "coupon_note_stated": "stated dated cash interest; no annual rate is inferred from it", "coupon_note_unknown": "the floating reference rate is unknown: coupon amounts are unknown, not zero", "conversion_note": "conversion retires principal for shares; it creates no cash receipt", "carrying_note": "an accounting carrying value is not a payoff amount; it is not used in any cash event",
                 "b0": "the scenario's share count does not change any archived holding weight", "b1": "no fund is assumed to take part in the issue", "b2": "a company shortfall or dilution is never multiplied by a fund weight", "b3": "partial tables are shown with their uncovered part, never scaled to 100 %",
                 "nc_dates": "snapshot dates differ: ", "nc_bases": "bases are kept separate; a holding, a held fund and a swap reference are never added", "authority": "a proposal only: nothing is applied, reviewed or approved"},
         "fr": {"STATED_CASH_EVENTS": "intérêts en espèces datés indiqués", "FIXED_RATE": "taux fixe", "FLOATING": "taux variable", "PRINCIPAL": "au principal", "ACCRETED": "montant capitalisé", "STATED_AMOUNT": "un montant indiqué", "ROUND_DOWN_CASH_IN_LIEU": "arrondi inférieur, soulte en espèces", "ROUND_DOWN_NO_CASH": "arrondi inférieur, sans soulte", "UNKNOWN": "inconnu",
                 "TERMS_COMPLETE": "modalités complètes", "INCOMPLETE_TERMS": "modalités manquantes", "UNSUPPORTED_FEATURE": "caractéristique non modélisée", "CONSOLIDATED": "groupe consolidé", "ENTITY_SPECIFIC": "une seule entité juridique", "INSTANT": "une date ponctuelle", "DURATION": "une période",
                 "CELL_TAG": "la balise de la cellule", "HEADER": "l'en-tête de colonne", "LEAD_IN": "le texte juste au-dessus du tableau", "DOCUMENT_CONVENTION": "une mention couvrant tout le document", "QUOTATION": "une citation", "USER_ASSUMPTION": "votre hypothèse", "NOT_STATED": "non indiqué",
                 "LOCATED": "localisé dans le document archivé", "AMBIGUOUS_OCCURRENCES": "trouvé plusieurs fois ; choisissez l'occurrence", "QUOTATION_NOT_FOUND": "la citation est introuvable", "DOCUMENT_NOT_IN_ARCHIVE": "le document n'est pas dans l'archive de ce bureau", "NO_DOCUMENT_PINNED": "aucun document n'est désigné", "DOCUMENT_AVAILABLE_NO_QUOTATION": "le document est disponible ; aucune citation",
                 "SOURCE_RESEARCH": "Recherche documentaire", "OWNER_POLICY": "Choix du propriétaire (pas un fait sourcé)", "SHOWN_IN_PARENTHESES": "entre parenthèses", "DASH_SHOWN": "un tiret (aucune valeur)", "TAG_NEGATED": "négatif selon la balise",
                 "coupon_note_stated": "intérêts en espèces datés indiqués ; aucun taux annuel n'en est déduit", "coupon_note_unknown": "le taux de référence variable est inconnu : les coupons sont inconnus, pas nuls", "conversion_note": "la conversion retire du principal contre des actions ; elle ne crée aucune entrée de trésorerie", "carrying_note": "une valeur comptable n'est pas un montant de remboursement ; elle n'entre dans aucun flux",
                 "b0": "le nombre d'actions du scénario ne modifie aucun poids de position archivé", "b1": "aucun fonds n'est supposé participer à l'émission", "b2": "un manque de trésorerie ou une dilution n'est jamais multiplié par un poids de fonds", "b3": "les tableaux partiels sont montrés avec leur part non couverte, jamais ramenés à 100 %",
                 "nc_dates": "les dates des instantanés diffèrent : ", "nc_bases": "les bases restent séparées ; une position, un fonds détenu et une référence de swap ne s'additionnent jamais", "authority": "une proposition seulement : rien n'est appliqué, validé ni approuvé"}}


def wd(k, lang):
    return WORDS["fr" if lang == "fr" else "en"].get(str(k), str(k))


def x(k, lang):
    return X["fr" if lang == "fr" else "en"][k]


def kl(k, lang):
    return KINDS["fr" if lang == "fr" else "en"].get(k, k)


def stl(k, lang):
    return STATUS["fr" if lang == "fr" else "en"].get(k, k)


def rsn(k, lang):
    return REASONS["fr" if lang == "fr" else "en"].get(k, k)


def refusal(exc, lang):
    code = getattr(exc, "code", None)
    if lang == "fr" and code in REFUSALS_FR:
        d = str(exc).split(": ", 1)[-1] if str(exc).startswith(f"{code}: ") else ""
        d_fr = K._fr_detail(d) if d else None                                       # R03-40 wb: the detail in French where its pattern is known, else labelled
        return REFUSALS_FR[code] + (f" ({d_fr})" if d_fr else (f" — détail technique (en anglais)\u00a0: {d}" if d else ""))
    return V.refusal(exc, lang)


def num(v, lang):
    return V.num(v, lang) if v is not None else "—"


def q1(q, k, d=""):
    return V.q1(q, k, d)


def shell(lang, title, body, q, flash=None):
    return K.shell(lang, title, "projects", f'<p class="banner">{e(x("not_a_decision", lang))}</p>' + body, q, flash=flash)


def tech(lang, body):
    return f'<details><summary>{e(x("tech", lang))}</summary>{body}</details>'


def origin_badge(o, lang, ref=None):
    """Source, hypothetical and unknown terms look different: a different word and a different mark."""
    if o == "SOURCE":
        r = ref if isinstance(ref, str) else (json.dumps(ref, ensure_ascii=False) if ref else "")
        return f'<span class="tag" data-origin="SOURCE">✓ {e(x("src", lang))}</span>' + (f' <span class="mut">{e(r[:120])}</span>' if r else "")
    if o == "ASSUMPTION":
        return f'<span class="tag" data-origin="ASSUMPTION" style="border-style:dashed">◇ {e(x("hyp", lang))}</span>'
    return f'<span class="tag" data-origin="UNKNOWN" style="border-style:dotted">? {e(x("unk", lang))}</span>'


def _rec(desk, q):
    return V._pid(desk, q)


def _links(lang, pid, **keep):
    items = [("/project/financing", "fin"), ("/project/financing/compare", "compare"), ("/project/financing/trace", "trace"), ("/project/financing/recovery", "recovery"), ("/project/financing/brief", "brief"), ("/project/financing/links", "links"), ("/project/financing/map", "map"), ("/project/financing/import", "import"), ("/project/context", "context"), ("/project/support", "support")]
    return '<nav aria-label="financing">' + " · ".join(V.a(p, lang, x(k, lang), pid=pid, **{k2: v for k2, v in keep.items() if v}) for p, k in items) + "</nav>"


def _back(lang, pid):
    return f'<p>{V.a("/project/financing", lang, x("back_fin", lang), pid=pid)} · {V.a("/project", lang, x("back", lang), pid=pid)}</p>'


def _alts(desk, pid):
    return [r for r in R.ResearchStore(desk.root).current("FINANCING") if r["body"].get("project") == pid]


def _cals(desk, rec):
    st = R.ResearchStore(desk.root); out = []
    for m in rec["body"]["members"]:
        if m["kind"] == "SCHEDULE":
            try:
                out.append(st.get(m["id"], int(m["rev"]) if m.get("rev") else None))
            except DeltaRefusal:
                pass
    seen = {}
    for c in out:
        seen[c["id"]] = st.history(c["id"])[-1]
    return list(seen.values())


def _cal_body(r):
    return {k: v for k, v in r["body"].items() if k not in ("project", "derived_from")}


# ---------------------------------------------------------------- the term form
LIST_FIELDS = ("payment_days", "cash_interest_events", "repayments")


def _fmt_list(f, v):
    if v is None:
        return ""
    if f == "payment_days":
        return ", ".join(f"{m}-{d}" for m, d in v)
    return "; ".join(f'{x_["date"]}:{x_["amount"]}' for x_ in v)


def _parse_list(f, s_):
    s_ = (s_ or "").strip()
    if not s_:
        return None
    try:
        if f == "payment_days":
            return [[int(p.split("-")[0]), int(p.split("-")[1])] for p in s_.replace(" ", "").split(",") if p]
        return [{"date": p.split(":")[0].strip(), "amount": p.split(":")[1].strip()} for p in s_.split(";") if p.strip()]
    except (IndexError, ValueError):
        raise DeltaRefusal("FIN_INPUT", f"{f}: write dated amounts as 2028-03-01:4; 2029-03-01:4 (payment days as 3-1, 9-1)") from None


def alt_from(q, *, aid="draft") -> dict:
    """The draft alternative exactly as the form states it. Empty value = unknown. Nothing is guessed."""
    kind = q1(q, "kind"); mu = q1(q, "mu") or "USD millions"
    a = {"schema": F.SCHEMA, "id": aid, "kind": kind, "label": R.clean_text(q1(q, "label"), 160) or kl(kind, "en"), "money_unit": mu, "share_unit": q1(q, "su") or "millions of shares", "price_unit": f"{mu.split(' ')[0]} per share", "terms": {}}
    if kind not in F.KINDS:
        raise DeltaRefusal("FIN_INPUT", "choose a kind")
    for f in F.KIND_FIELDS[kind]:
        raw = q1(q, f"t_{f}").strip(); o = q1(q, f"o_{f}") or "ASSUMPTION"; ref = R.clean_text(q1(q, f"r_{f}"), 300)
        if raw == "" and o != "UNKNOWN":
            continue
        val = _parse_list(f, raw) if f in LIST_FIELDS else (raw or None)
        t = {"value": val, "origin": "UNKNOWN" if val is None else o}
        if ref:
            t["ref"] = ref
        a["terms"][f] = t
    g = q1(q, "gate").strip()
    if g:
        a["gate"] = G.parse(g); conds = {}
        for part in [p for p in q1(q, "conds").split(",") if p.strip()]:
            if "=" not in part:
                raise DeltaRefusal("GATE_INPUT", f"write each condition as name=TRUE, FALSE or UNKNOWN, not {part.strip()!r}")
            n, v = part.split("=", 1); conds[n.strip()] = {"state": v.strip().upper(), "basis": "ASSUMPTION"}
        a["conditions"] = conds
    feats = [f_ for f_ in (q.get("feat") or []) if f_] if isinstance(q.get("feat"), list) else [f_ for f_ in q1(q, "feats").split(",") if f_]
    if feats:
        a["features"] = feats
    return a


def _form_fields(alt_q, kind, lang, a=None):
    rows = []
    for f in F.KIND_FIELDS[kind]:
        t = F.term(a, f) if a else {"value": q1(alt_q, f"t_{f}") or None, "origin": q1(alt_q, f"o_{f}") or "ASSUMPTION", "ref": q1(alt_q, f"r_{f}") or None}
        v = _fmt_list(f, t["value"]) if f in LIST_FIELDS and isinstance(t["value"], list) else (t["value"] or "")
        o = t["origin"] if t["value"] is not None else (q1(alt_q, f"o_{f}") or "ASSUMPTION")
        unit = F._unit_of(f, {"money_unit": q1(alt_q, "mu") or (a or {}).get("money_unit") or "USD millions", "share_unit": "millions of shares"}) or ""
        sel = "".join(f'<option value="{k}"{" selected" if o == k else ""}>{e({"ASSUMPTION": x("hyp", lang), "SOURCE": x("src", lang), "UNKNOWN": x("unk", lang)}[k])}</option>' for k in ("ASSUMPTION", "SOURCE", "UNKNOWN"))
        rows.append(f'<tr><th scope="row"><label for="t_{f}">{_tk(f, lang)}</label></th><td><input id="t_{f}" name="t_{f}" value="{K.esc_exact(v)}"></td><td class="mut">{e(unit)}</td><td><select name="o_{f}" aria-label="{e(x("origin", lang))} {e(_tl(f, lang))}">{sel}</select></td><td><input name="r_{f}" value="{K.esc_exact(t.get("ref") if isinstance(t.get("ref"), str) else (json.dumps(t.get("ref")) if t.get("ref") else ""))}" aria-label="{e(x("ref", lang))} {e(f)}"></td></tr>')
    return f'<div class="tw" tabindex="0"><table><caption>{e(x("terms", lang))}</caption><thead><tr><th scope="col">{e(x("field", lang))}</th><th scope="col">{e(x("value", lang))}</th><th scope="col">{e(x("unit", lang))}</th><th scope="col">{e(x("origin", lang))}</th><th scope="col">{e(x("ref", lang))}</th></tr></thead><tbody>{"".join(rows)}</tbody></table></div>'


def term_form(desk, lang, pid, q, *, kind, a=None, parent=None):
    g = (G.text(a["gate"]) if a and a.get("gate") else q1(q, "gate"))
    conds = ", ".join(f'{k}={v["state"]}' for k, v in ((a or {}).get("conditions") or {}).items()) if a else q1(q, "conds")
    feats = set((a or {}).get("features") or q.get("feat") or [])
    fts = "".join(f'<label><input type="checkbox" name="feat" value="{k}"{" checked" if k in feats else ""}> {e(v[0])}</label>' for k, v in F.UNSUPPORTED.items())
    head = (V.hid("pid", pid) + V.hid("kind", kind) + V.hid("mode", "preview") + (V.hid("alt", parent["id"]) + V.hid("prev_rev", parent["revision"]) if parent else "")
            + f'<div class="grid"><label>{e(x("label", lang))}<input name="label" value="{K.esc_exact((a or {}).get("label") or q1(q, "label"))}"></label><label>{e(x("mu", lang))}<select name="mu">' + "".join(f'<option{" selected" if ((a or {}).get("money_unit") or q1(q, "mu") or "USD millions") == u else ""}>{u}</option>' for u in [f"{c} {s}".strip() for c in F.CURRENCIES for s in ("millions", "thousands", "")]) + "</select></label>"
            + f'<label>{e(x("su", lang))}<select name="su">' + "".join(f'<option{" selected" if ((a or {}).get("share_unit") or q1(q, "su") or "millions of shares") == u else ""}>{u}</option>' for u in F.SHARE_SCALES) + "</select></label></div>")
    gate = (f'<fieldset><legend>{e(x("gate", lang))}</legend><label>{e(x("gate", lang))}<input name="gate" value="{K.esc_exact(g)}" placeholder="permit AND draw_acceptance" style="width:100%"></label><label>{e(x("conds", lang))}<input name="conds" value="{K.esc_exact(conds)}" placeholder="permit=TRUE, draw_acceptance=UNKNOWN" style="width:100%"></label></fieldset>') if kind in ("DEBT", "EQUITY") else ""
    return (f'{K.prg_open("/project/financing", lang)}' + V.hid("lang", lang) + head + _form_fields(q, kind, lang, a) + gate + f'<details><summary>{e(x("feats", lang))}</summary>{fts}</details>'
            + f'<p><button>{e(x("preview", lang))}</button> {V.a("/project/financing", lang, x("cancel", lang), pid=pid, alt=(parent or {}).get("id"))}</p></form>')


def preview_html(lang, pv):
    rows = [[_tk(t["field"], lang), e(_fmt_list(t["field"], t["value"]) if isinstance(t["value"], list) else (wd(t["value"], lang) if t["value"] is not None else "—")), e(t["unit"] or ""), origin_badge(t["origin"], lang, t.get("ref"))] for t in pv["terms"]]
    out = [K.table(x("terms", lang), [x("field", lang), x("value", lang), x("unit", lang), x("origin", lang)], rows, numeric_from=9)]
    o = pv["outputs"]; ol = []
    for k in ("gross", "fees", "net_proceeds", "redemption_amount", "cash_due", "new_shares", "existing_shares", "post_shares", "principal_retired", "cash_receipt"):
        v = o.get(k)
        if v is None:
            continue
        if isinstance(v, dict):
            ol.append(f'<li>{_tk(k, lang)}{_frtypo.colon(lang)} <span class="una">{e(x("blank", lang))} {e(_term_names(v.get("blocked_by") or [], lang))}</span></li>')
        elif k in ("new_shares", "post_shares") and share_nd(pv):                # R03-43 xb: no determined count while an unsupported feature applies
            L_ = _ND["fr" if lang == "fr" else "en"]
            ol.append(f'<li>{_tk(k, lang)}{_frtypo.colon(lang)} <span class="una" data-shares-not-determined="{e(k)}">{e(L_[0])} ({e(L_[1])}{e(L_[6])}{e(", ".join(share_nd(pv)))})</span></li>')
        else:
            ol.append(f'<li>{_tk(k, lang)}{_frtypo.colon(lang)} <b>{e(num(v, lang))}</b> {e(pv["share_unit"] if "share" in k else pv["money_unit"])}</li>')
    ow = o.get("ownership")
    if isinstance(ow, dict) and ow.get("retained_exact") and not share_nd(pv):
        ol.append(f'<li>{e(x("kept", lang))}{_frtypo.colon(lang)} <b>{e(ow["retained_exact"])}</b> ({e(num(ow["retained_percent_display"], lang))} %) · {e(x("newfrac", lang))}{_frtypo.colon(lang)} {e(ow["new_exact"])} ({e(num(ow["new_percent_display"], lang))} %)</li>')
    if isinstance(o.get("obligations"), dict) and "principal" in o["obligations"]:
        ob = o["obligations"]; ol.append(f'<li>{e(x("obl", lang))}{_frtypo.colon(lang)} principal {e(num(ob["principal"], lang))} ; {"interest" if lang != "fr" else "intérêts"} {e(num(ob["interest"], lang) if ob["interest"] is not None else x("unk", lang))}</li>')
    if o.get("coupon_note"):
        ol.append(f'<li class="mut">{e(wd("coupon_note_unknown" if "unknown" in o["coupon_note"] else "coupon_note_stated", lang))}</li>')
    if o.get("conversion_note"):
        ol.append(f'<li class="mut">{e(wd("conversion_note", lang))}</li>')
    if o.get("carrying_amount_display_only"):
        ol.append(f'<li class="mut">{e(wd("carrying_note", lang))}{_frtypo.colon(lang)} {e(num(o["carrying_amount_display_only"]["value"], lang))}</li>')
    out.append(f'<section><h3>{e(x("outputs", lang))}</h3><ul class=c>{"".join(ol)}</ul></section>')
    if pv["missing"]:
        out.append(f'<section><h3>{e(x("missing", lang))}</h3><ul class=c>' + "".join(f'<li><b>{_tk(m["field"], lang)}</b> — {e(x("blocks", lang))}{_frtypo.colon(lang)} {e(_term_names(m["blocks"], lang) or "—")}</li>' for m in pv["missing"]) + "</ul></section>")
    if pv["unsupported"]:
        out.append(f'<section><h3>{e(x("unsupported", lang))}</h3><ul class=c>' + "".join(f'<li class="una">{e(u["what"])} — {e(x("need", lang))}{_frtypo.colon(lang)} {e(u["missing"])}</li>' for u in pv["unsupported"]) + "</ul></section>")
    if pv["events"]:
        out.append(f'<section><h3>{e(x("events", lang))}</h3>' + K.table(x("events", lang), [x("date", lang), x("terms", lang), x("amount", lang), x("account", lang), x("origin", lang)], [[e(ev["date"]), e(ev["label"]), e(num(ev["amount"], lang)), e(ev.get("account") or ev.get("use") or ""), origin_badge(ev.get("origin"), lang)] for ev in pv["events"]], numeric_from=2) + "</section>")
    if pv.get("gate"):
        gt = pv["gate"]; tv = {"TRUE": ("true", "vrai"), "FALSE": ("false", "faux"), "UNKNOWN": ("unknown", "inconnu")}
        out.append(f'<p>{e(x("gate", lang))}{_frtypo.colon(lang)} <code>{e(gt["text"])}</code> → {e(tv[gt["value"]][lang == "fr"])}; ' + ", ".join(f'{e(k)} = {e(tv[v["state"]][lang == "fr"])}' for k, v in gt["conditions"].items()) + "</p>")
    out.append(f'<p class="mut">{e(wd(pv["answer_state"], lang))}</p>' + tech(lang, f'<p class="mut">answer_state={e(pv["answer_state"])} · preview_digest={e(pv["preview_digest"])} · engine={e(pv["engine"])}</p>'))
    return "".join(out)


def v_financing(desk, lang, q, csrf, flash=None):
    rec = _rec(desk, q); pid = rec["id"]; mode = q1(q, "mode"); aid = q1(q, "alt"); st = R.ResearchStore(desk.root); out = [f'<p>{e(x("lead", lang))}</p>', V._isolated_note(desk, lang), _links(lang, pid, alt=aid)]
    if mode == "new" or (mode == "edit" and aid):
        parent = st.get(aid) if mode == "edit" else None; kind = (parent or {}).get("body", {}).get("kind") or q1(q, "kind")
        if kind not in F.KINDS:
            raise DeltaRefusal("FIN_INPUT", "choose a kind")
        out.append(f'<section><h2>{e(kl(kind, lang))}</h2>' + term_form(desk, lang, pid, q, kind=kind, a=F._alt_body(parent) if parent else None, parent=parent) + "</section>")
        return shell(lang, x("fin", lang), "".join(out) + _back(lang, pid), q, flash=flash)
    if mode == "preview":
        parent = st.get(aid) if aid else None
        a = alt_from(q, aid=aid or "draft"); pv = F.preview(a)
        keep = "".join(V.hid(k, v[0] if isinstance(v, list) else v) for k, v in q.items() if k not in ("lang", "mode", "feat") and (v[0] if isinstance(v, list) else v)) + "".join(V.hid("feat", f_) for f_ in (a.get("features") or []))
        save = f'<form method="post" action="{e(K.href("/project/financing/save", lang, {}))}">{V.hid("csrf", csrf)}{keep}{V.hid("preview_digest", pv["preview_digest"])}<button>{e(x("save", lang))}</button> {V.a("/project/financing", lang, x("cancel", lang), pid=pid, alt=aid)}</form>'
        editq = {k: (v[0] if isinstance(v, list) else v) for k, v in q.items() if k not in ("mode", "lang", "feat")}
        out.append(f'<section><h2>{e(x("prev_h", lang))}{_frtypo.colon(lang)} {e(a["label"])}</h2>{preview_html(lang, pv)}{save}<p>{V.a("/project/financing", lang, x("edit", lang), **dict(editq, mode="new" if not aid else "edit"))}</p></section>')
        return shell(lang, x("fin", lang), "".join(out) + _back(lang, pid), q, flash=flash)
    alts = _alts(desk, pid)
    if alts:
        rows = [[V.a("/project/financing", lang, r["name"], pid=pid, alt=r["id"]), e(kl(r["body"]["kind"], lang)), e(f'v{r["revision"]}'), e(wd(F.preview(F._alt_body(r))["answer_state"], lang))] for r in sorted(alts, key=lambda r: int(r["id"].split("-")[1]))]
        out.append(K.table(x("alts", lang), [x("label", lang), x("kind", lang), x("versions", lang), x("status", lang)], rows, numeric_from=9))
    else:
        out.append(f'<p>{e(x("none", lang))}</p>')
    if aid:
        r = st.get(aid, int(q1(q, "rev")) if q1(q, "rev").isdecimal() else None); a = F._alt_body(r); pv = F.preview(a)
        hist = st.history(aid)
        vers = "".join(f'<li>{V.a("/project/financing", lang, "v" + str(h["revision"]), pid=pid, alt=aid, rev=h["revision"])}' + (f' — {e(F.journal_diff(F._alt_body(hist[i - 1]), F._alt_body(h))["description"])}' if i else "") + "</li>" for i, h in enumerate(hist))
        out.append(f'<section><h2>{e(r["name"])} (v{r["revision"]})</h2>{preview_html(lang, pv)}<p>{V.a("/project/financing", lang, x("edit", lang), pid=pid, alt=aid, mode="edit")}</p>'
                   f'<details><summary>{e(x("deriv", lang))}</summary><pre style="white-space:pre-wrap">{e(json.dumps(F.derivation(a), indent=1, ensure_ascii=False))}</pre></details><h3>{e(x("versions", lang))}</h3><ul class=c>{vers}</ul></section>')
        cals = _cals(desk, rec)
        if cals:
            sc = q1(q, "sc") or cals[-1]["id"]
            opts = "".join(f'<option value="{K.esc_exact(c["id"])}"{" selected" if c["id"] == sc else ""}>{e(c["name"])}</option>' for c in cals)
            out.append(f'<section><h2>{e(x("run", lang))}</h2>' + V.fm("/project/financing", lang, V.hid("pid", pid) + V.hid("alt", aid) + V.hid("mode", "run") + f'<label>{e(x("cal", lang))}<select name="sc">{opts}</select></label>', csrf, button=x("run_btn", lang), method="prg"))
            if mode == "run":
                c = st.history(sc)[-1]
                try:
                    res = F.run(_cal_body(c), [a]); out.append(run_html(lang, res, pid, sc, aid))
                except DeltaRefusal as exc:
                    out.append(f'<p class="flash" role="alert">{e(refusal(exc, lang))}</p>')
            out.append("</section>")
    out.append(f'<section><h2>{e(x("new", lang))}</h2>' + V.fm("/project/financing", lang, V.hid("pid", pid) + V.hid("mode", "new") + f'<label>{e(x("kind", lang))}<select name="kind">' + "".join(f'<option value="{k}">{e(kl(k, lang))}</option>' for k in F.KINDS) + "</select></label>", csrf, button=x("start", lang), method="prg") + "</section>")
    return shell(lang, x("fin", lang), "".join(out) + _back(lang, pid), q, flash=flash)


def run_html(lang, res, pid, sc, aid):
    rows = []
    for b in res["branches"]:
        ff = b.get("first_unmet_date")
        rows.append([e(", ".join(f"{k.split('.', 1)[-1]} = {({'TRUE': 'vrai', 'FALSE': 'faux'} if lang == 'fr' else {'TRUE': 'true', 'FALSE': 'false'})[v]}" for k, v in b["assignment"].items()) or "—"), e(stl(b["status"], lang)), e(f'{ff["date"]}: {num(ff["due"], lang)} {x("due", lang)}, {num(ff["shortfall"], lang)} {x("short", lang)}' if ff else "—"),
                     e("; ".join(f'{i["date"]} {num(i["amount"], lang)}' for i in b["included"]) or "—"), e("; ".join(rsn(z["reason"], lang) for z in b["excluded"]) or "—"), e("; ".join(f'{z["date"]} {num(z["amount"], lang)}' for z in b["late_receipts"]) or "—"), e(num(b["end_total"], lang))])
    out = f'<h3>{e(x("result", lang))}{_frtypo.colon(lang)} {e(stl(res["status"], lang))}</h3>' + K.table(x("branches", lang), [x("assign", lang), x("result", lang), x("first", lang), x("incl", lang), x("excl", lang), x("late", lang), x("final", lang)], rows, numeric_from=6)
    if res["missing_evidence"]:
        out += f'<p class="una">{e(", ".join(res["missing_evidence"]))}</p>'
    if res["after_horizon"]:
        out += f'<p class="mut">{e(x("after_h", lang))}{_frtypo.colon(lang)} ' + "; ".join(f'{e(z["date"])} {e(z["label"])} {e(num(z["amount"], lang))}' for z in res["after_horizon"]) + "</p>"
    out += f'<p>{V.a("/project/financing/trace", lang, x("trace", lang), pid=pid, sc=sc, alts=aid)} · {V.a("/project/financing/compare", lang, x("compare", lang), pid=pid, sc=sc, alts=aid)}</p>'
    return out + tech(lang, f'<p class="mut">status={e(res["status"])} · funded_claim={e(res["funded_claim"])} · branches {e(res["branches_tested"])}/{e(res["branches_total"])} (limit {e(res["branch_limit"])}) · result_digest={e(res["result_digest"])}</p><p class="mut">{e(res["statement"])}</p>')


# ---------------------------------------------------------------- comparison
def _sel_alts(desk, q):
    ids = [i for i in q1(q, "alts").split(",") if i][:F.MAX_ALTERNATIVES]
    st = R.ResearchStore(desk.root)
    return [st.history(i)[-1] for i in ids]


# R03-43 xb (DC06e trace): a conversion or equity alternative with a feature this workbench does not model (PIK interest, mixed settlement,
# variable ratio, anti-dilution, make-whole, cashless exercise, call/put rights, an undeclared feature) has no determined share count: the
# preview engine still computes the plain-instrument count (its digests and saved comparisons are unchanged), so every current view
# shows those share figures as not determined and names the feature. Tax effects do not change a share count.
_SHARE_NEUTRAL_FEATURES = ("TAX",)
_ND = {"en": ("not determined", "unsupported feature", "share counts in {unit}", "Corrections at reading", "{label}: share figures not determined: unsupported feature {feats}. A result statement that shows a share count for it describes the plain instrument without that feature.",
              "{label}: share counts are in {unit}; a result statement that says \u2018million\u2019 for this alternative was written in the alternative\u2019s own unit ({unit}), not in millions.", ": "),
       "fr": ("non déterminé", "caractéristique non prise en charge", "nombres d’actions en {unit}", "Corrections à la lecture", "{label}\u00a0: chiffres d’actions non déterminés\u00a0: caractéristique non prise en charge {feats}. Un énoncé de résultat qui donne un nombre d’actions pour cette option décrit l’instrument simple sans cette caractéristique.",
              "{label}\u00a0: les nombres d’actions sont en {unit}\u00a0; un énoncé de résultat qui dit «\u00a0millions\u00a0» pour cette option a été écrit dans l’unité de l’option ({unit}), pas en millions.", "\u00a0: ")}


def share_nd(c) -> list:
    """Unsupported features that leave an alternative's (or a comparison column's) share count undetermined."""
    if (c or {}).get("kind") not in ("CONVERSION", "EQUITY"):
        return []
    return [u.get("feature") if isinstance(u, dict) else str(u) for u in (c.get("unsupported") or []) if (u.get("feature") if isinstance(u, dict) else str(u)) not in _SHARE_NEUTRAL_FEATURES]


def share_units(desk, alt_refs) -> dict:
    """{alternative id: share unit} of the alternatives behind a comparison (read only; an unreadable record is left out)."""
    st = R.ResearchStore(desk.root); out = {}
    for a in alt_refs or []:
        try:
            r_ = st.get(a["id"], a.get("rev")) if isinstance(a, dict) else st.history(a)[-1]
            out[r_["id"]] = (r_["body"] or {}).get("share_unit") or "millions of shares"
        except (DeltaRefusal, KeyError, IndexError, TypeError):
            continue
    return out


def corrections_data(cols, units) -> list:
    """R03-44 ye (R0344-YE-01): the read_corrections of a financing brief as data, for the brief's JSON export (derived; never part of the
    brief, its claims or brief_digest). Before, the JSON export carried 'new shares 333,333 million …' for an alternative whose unsupported
    feature leaves the share count undetermined, with nothing saying so (the page and the print showed the correction)."""
    out = []
    for c in cols:
        f_ = share_nd(c); u = units.get(c.get("id")); cid = c.get("id")
        if f_:
            out.append({"claim": f"shares-{cid}", "alternative": cid, "code": "SHARES_NOT_DETERMINED", "conversion_status": "CONVERSION_BLOCKED" if c.get("kind") == "CONVERSION" else "SHARE_COUNT_UNKNOWN",
                        "unsupported_features": f_, "use_share_figures": False,
                        "en": _ND["en"][4].format(label=c.get("label") or cid, feats=", ".join(f_)), "fr": _ND["fr"][4].format(label=c.get("label") or cid, feats=", ".join(f_))})
        elif u and u != "millions of shares" and cid != "BASELINE" and c.get("new_shares") is not None:
            out.append({"claim": f"shares-{cid}", "alternative": cid, "code": "SHARE_UNIT_NOT_MILLIONS", "share_unit": u, "use_share_figures": True,
                        "en": _ND["en"][5].format(label=c.get("label") or cid, unit=u), "fr": _ND["fr"][5].format(label=c.get("label") or cid, unit=u)})
    return out


def read_corrections(lang, cols, units) -> str:
    """Read-time corrections beside a financing brief (nothing saved; brief digests unchanged)."""
    L = _ND["fr" if lang == "fr" else "en"]; li = []
    for c in cols:
        f_ = share_nd(c); u = units.get(c.get("id"))
        if f_:
            li.append(f'<li data-shares-not-determined="{e(c.get("id") or "")}">{e(L[4].format(label=c.get("label") or c.get("id"), feats=", ".join(f_)))}</li>')
        elif u and u != "millions of shares" and c.get("id") != "BASELINE" and c.get("new_shares") is not None:
            li.append(f'<li data-share-unit="{e(u)}">{e(L[5].format(label=c.get("label") or c.get("id"), unit=u))}</li>')
    return f'<section data-read-corrections="1"><h2>{e(L[3])}</h2><ul class=c>{"".join(li)}</ul></section>' if li else ""


# ---------------------------------------------------------------- R03-45 ze (order §15): the nine comparison fields of each alternative
GL = {"en": {"h": "What each alternative changes", "lead": "Read from each alternative's own terms and from this comparison (derived when the page is read; nothing is saved).",
             "not_guaranteed": "Financing access is not guaranteed: an alternative's cash arrives only if every condition listed for it holds; terms entered here are hypotheses or cited terms, not a commitment from a lender or investor.",
             "cash_received": "Cash received", "cost": "Financing cost", "debt_added": "Debt added", "interest": "Interest obligation", "runway": "Cash runway effect",
             "first_risk": "First payment risk", "dilution": "Shareholder dilution", "assumptions": "Remaining assumptions", "feasibility": "Conditions affecting feasibility",
             "net_of": "{net} net ({gross} gross − {fees} fees) on {date}", "net_nodate": "{net} net ({gross} gross − {fees} fees); receipt date not stated", "none_cash": "none (no cash receipt)",
             "pays": "none: pays {amt} in cash", "fees_int": "fees {fees} + interest {int} = {tot}", "fees_int_unk": "fees {fees} + interest unknown", "fees_only": "fees {fees}", "no_cash_cost": "principal paid in shares (see dilution); cash interest {ci}",
             "unknown": "unknown ({why})", "added": "+{p} principal", "retired": "−{p} principal retired", "zero": "0", "int_none": "0 (no interest-bearing debt added)", "int_unknown": "unknown (coupon amounts unknown)",
             "runway": "lowest headroom {h} (baseline {b}; change {d}); end cash {f} (baseline {fb})", "runway_nc": "not compared: this column's basis differs from the baseline",
             "first": "{date}: {due} due, {short} short", "first_none": "no listed payment unmet in the horizon", "dil": "{n} new shares = {pct} % of the count after", "dil_none": "no new shares",
             "dil_nd": "not determined ({why})", "assume": "hypothetical: {h}", "unknown_terms": "unknown: {u}", "assume_none": "none stated", "date": "cash only from {date}", "on_date": "takes effect on {date}", "sep": "; ", "account": "paid into account {acct}",
             "gate": "condition {g}: {state}", "gate_unknown": "unknown conditions: {u}", "facility": "facility {f} (capacity {c})", "auth": "needs {n} shares; {a} authorized available", "unsupported": "unsupported feature: {f}",
             "after_h": "after the horizon: {items}", "missing": "missing terms: {m}", "na": "—"},
      "fr": {"h": "Ce que change chaque option", "lead": "Lu dans les modalités de chaque option et dans cette comparaison (calculé à la lecture de la page ; rien n’est enregistré).",
             "not_guaranteed": "L’accès au financement n’est pas garanti : la trésorerie d’une option n’arrive que si chacune des conditions listées pour elle est remplie ; les modalités saisies ici sont des hypothèses ou des modalités citées, pas un engagement d’un prêteur ou d’un investisseur.",
             "cash_received": "Trésorerie reçue", "cost": "Coût du financement", "debt_added": "Dette ajoutée", "interest": "Intérêts à payer", "runway": "Effet sur l’autonomie de trésorerie",
             "first_risk": "Premier paiement à risque", "dilution": "Dilution des actionnaires", "assumptions": "Hypothèses restantes", "feasibility": "Conditions de faisabilité",
             "net_of": "{net} net ({gross} brut − {fees} de frais) le {date}", "net_nodate": "{net} net ({gross} brut − {fees} de frais) ; date de réception non indiquée", "none_cash": "aucune (pas d’encaissement)",
             "pays": "aucune : paie {amt} en espèces", "fees_int": "frais {fees} + intérêts {int} = {tot}", "fees_int_unk": "frais {fees} + intérêts inconnus", "fees_only": "frais {fees}", "no_cash_cost": "principal payé en actions (voir la dilution) ; intérêts en espèces {ci}",
             "unknown": "inconnu ({why})", "added": "+{p} de principal", "retired": "−{p} de principal remboursé", "zero": "0", "int_none": "0 (aucune dette portant intérêt ajoutée)", "int_unknown": "inconnus (montants des coupons inconnus)",
             "runway": "marge minimale {h} (base {b} ; écart {d}) ; trésorerie finale {f} (base {fb})", "runway_nc": "non comparé : la base de cette colonne diffère du scénario de base",
             "first": "{date} : {due} dus, manque {short}", "first_none": "aucun paiement listé non couvert dans l’horizon", "dil": "{n} actions nouvelles = {pct} % du nombre après", "dil_none": "aucune action nouvelle",
             "dil_nd": "non déterminé ({why})", "assume": "hypothétiques : {h}", "unknown_terms": "inconnues : {u}", "assume_none": "aucune indiquée", "date": "trésorerie seulement à partir du {date}", "on_date": "prend effet le {date}", "sep": " ; ", "account": "versée au compte {acct}",
             "gate": "condition {g} : {state}", "gate_unknown": "conditions inconnues : {u}", "facility": "facilité {f} (capacité {c})", "auth": "exige {n} actions ; {a} autorisées disponibles", "unsupported": "caractéristique non prise en charge : {f}",
             "after_h": "après l’horizon : {items}", "missing": "modalités manquantes : {m}", "na": "—"}}
GLANCE_FIELDS = ("cash_received", "cost", "debt_added", "interest", "runway", "first_risk", "dilution", "assumptions", "feasibility")


TERM_LABELS = {
    'amount': ('Amount', 'Montant'),
    'fees': ('Fees', 'Frais'),
    'availability_date': ('Available from', 'Date de disponibilité'),
    'borrower': ('Borrower', 'Emprunteur'),
    'receiving_account': ('Receiving account', 'Compte destinataire'),
    'maturity': ('Maturity', 'Échéance'),
    'coupon_basis': ('Coupon basis', 'Base du coupon'),
    'rate_percent': ('Interest rate (%)', 'Taux d’intérêt (%)'),
    'reference_percent': ('Reference rate (%)', 'Taux de référence (%)'),
    'spread_percent': ('Spread (%)', 'Écart (%)'),
    'accrual_start': ('Interest accrual start', 'Début du calcul des intérêts'),
    'first_payment': ('First payment', 'Premier paiement'),
    'payment_days': ('Payment days', 'Jours de paiement'),
    'cash_interest_events': ('Cash interest payments', 'Paiements d’intérêts en espèces'),
    'repayments': ('Repayments', 'Remboursements'),
    'facility': ('Credit facility', 'Facilité de crédit'),
    'facility_capacity': ('Credit limit', 'Plafond de crédit'),
    'paying_use': ('Payment purpose', 'Objet du paiement'),
    'gross_proceeds': ('Gross proceeds', 'Produit brut'),
    'issue_price': ('Issue price', 'Prix d’émission'),
    'existing_shares': ('Existing shares', 'Actions existantes'),
    'settlement_date': ('Settlement date', 'Date de règlement'),
    'fractional_share_policy': ('Fractional share rule', 'Règle sur les fractions d’action'),
    'authorized_shares_available': ('Authorized shares available', 'Actions autorisées disponibles'),
    'share_class': ('Share class', 'Catégorie d’actions'),
    'instrument': ('Instrument', 'Instrument'),
    'original_principal': ('Original principal', 'Capital initial'),
    'redemption_basis': ('Redemption basis', 'Base de remboursement'),
    'redemption_amount': ('Redemption amount', 'Montant du remboursement'),
    'carrying_amount': ('Carrying amount', 'Valeur comptable'),
    'cash_interest_due': ('Cash interest due', 'Intérêts en espèces exigibles'),
    'date': ('Date', 'Date'),
    'conversion_price': ('Conversion price', 'Prix de conversion'),
    'conversion_rate_per_1000': ('Conversion rate per 1,000', 'Taux de conversion par tranche de 1 000'),
    'interest_date': ('Interest payment date', 'Date de paiement des intérêts'),
    'new_shares': ('New shares', 'Nouvelles actions'),
    'post_shares': ('Shares after financing', 'Actions après financement'),
    'ownership': ('Ownership', 'Participation'),
    'net_proceeds': ('Net proceeds', 'Produit net'),
    'cash_due': ('Cash due', 'Montant exigible'),
    'obligations': ('Obligations', 'Obligations'),
}


TERM_LABELS.update({'gross': ('Gross proceeds', 'Produit brut'), 'principal_retired': ('Principal retired', 'Capital remboursé'),
                    'cash_receipt': ('Cash received', 'Encaissement')})


def _tl(f, lang):
    """R03-48 lead (R0348-LEAD-TERM-LABELS, order s27): a term's customer name (EN/FR); the stored key is never shown as the label."""
    return TERM_LABELS[f][lang == "fr"] if f in TERM_LABELS else str(f).replace("_", " ")


def _tk(f, lang):
    """The label in a span that keeps the stored key as data (data-term) for anyone who needs the exact field."""
    return f'<span data-term="{e(f)}">{e(_tl(f, lang))}</span>'


def _term_names(fields, lang):
    return ", ".join(_tl(f, lang) for f in fields)


def glance(res: dict, previews: dict, lang: str = "en") -> dict:
    """{column id: {field: text}} for the nine fields of order §15, read from the comparison result (cash, headroom, first unmet date, shares)
    and each alternative's preview (proceeds, fees, principal, interest, dates, conditions). Derived at read time; never saved and never part of
    a comparison's result_digest (saved comparisons and their replays are unchanged). A field whose input is unknown says so; nothing is zero-filled."""
    L = GL["fr" if lang == "fr" else "en"]; n_ = lambda v: num(v, lang) if v is not None else L["na"]  # noqa: E731
    cols = res.get("columns") or []; base = cols[0] if cols else {}
    diffs = {d_["id"]: d_ for d_ in res.get("differences_vs_baseline") or []}
    out = {}
    for c in cols:
        cid = c.get("id"); pv = previews.get(cid); o = (pv or {}).get("outputs") or {}; kind = c.get("kind"); g = {}; al = (pv or {}).get("_alt") or {}
        if c.get("refused"):
            out[cid] = {k: L["unknown"].format(why=c["refused"].get("code")) for k in GLANCE_FIELDS}; continue
        blk = lambda k: _term_names((o.get(k) or {}).get("blocked_by") or [], lang) if isinstance(o.get(k), dict) else ""  # noqa: E731
        if kind in ("DEBT", "EQUITY"):
            dt = F.term(al, "availability_date" if kind == "DEBT" else "settlement_date")["value"] if pv else None
            g["cash_received"] = (L["net_of" if dt else "net_nodate"].format(net=n_(o["net_proceeds"]), gross=n_(o.get("gross")), fees=n_(o.get("fees")), date=dt) if isinstance(o.get("net_proceeds"), str)
                                  else L["unknown"].format(why=blk("net_proceeds") or "net_proceeds"))
        elif kind == "REDEMPTION":
            g["cash_received"] = L["pays"].format(amt=n_(o["cash_due"])) if isinstance(o.get("cash_due"), str) else L["unknown"].format(why=blk("cash_due") or "cash_due")
        else:
            g["cash_received"] = L["none_cash"] if kind == "CONVERSION" else L["na"]
        ob = o.get("obligations") if isinstance(o.get("obligations"), dict) and "blocked_by" not in o["obligations"] else None
        if kind == "DEBT":
            fees = o.get("fees")
            if ob is None:
                g["cost"] = L["unknown"].format(why=blk("obligations") or "obligations"); g["interest"] = g["cost"]; g["debt_added"] = g["cost"]
            else:
                g["cost"] = (L["fees_int"].format(fees=n_(fees), int=n_(ob["interest"]), tot=n_(str(F.D(fees) + F.D(ob["interest"])))) if ob.get("interest") is not None and fees is not None
                             else L["fees_int_unk"].format(fees=n_(fees)))
                g["interest"] = n_(ob["interest"]) if ob.get("interest") is not None else L["int_unknown"]
                g["debt_added"] = L["added"].format(p=n_(F.term(al, "amount")["value"]))
        elif kind == "EQUITY":
            g["cost"] = L["fees_only"].format(fees=n_(o.get("fees"))) if o.get("fees") is not None else L["unknown"].format(why="fees")
            g["debt_added"] = L["zero"]; g["interest"] = L["int_none"]
        elif kind in ("REDEMPTION", "CONVERSION"):
            g["cost"] = (L["pays"].format(amt=n_(o["cash_due"])) if isinstance(o.get("cash_due"), str) else L["unknown"].format(why=blk("cash_due") or "cash_due")) if kind == "REDEMPTION" else L["no_cash_cost"].format(ci=n_(F.term(al, "cash_interest_due")["value"]) if F.term(al, "cash_interest_due")["value"] is not None else L["unknown"].format(why="cash_interest_due"))
            g["debt_added"] = L["retired"].format(p=n_(o["principal_retired"])) if o.get("principal_retired") is not None else L["unknown"].format(why="original_principal")
            ci = F.term(al, "cash_interest_due")["value"] if pv else None
            g["interest"] = n_(ci) if ci is not None else L["unknown"].format(why="cash_interest_due")
        else:
            g.update(cost=L["na"], debt_added=L["na"], interest=L["na"])
        if cid == "BASELINE":
            g["runway"] = L["runway"].format(h=n_(c.get("min_headroom")), b=n_(c.get("min_headroom")), d=n_("0"), f=n_(c.get("final_cash")), fb=n_(c.get("final_cash")))
        elif cid in diffs and res.get("comparable"):
            g["runway"] = L["runway"].format(h=n_(c.get("min_headroom")), b=n_(base.get("min_headroom")), d=n_(diffs[cid].get("min_headroom")), f=n_(c.get("final_cash")), fb=n_(base.get("final_cash")))
        else:
            g["runway"] = L["runway_nc"]
        fu = c.get("first_unmet_date")
        g["first_risk"] = L["first"].format(date=fu["date"], due=n_(fu.get("due")), short=n_(fu.get("shortfall"))) if fu else (L["first_none"] if c.get("status") == "HOLDS" else stl(c.get("status"), lang))
        nd = share_nd(c)
        if nd:
            g["dilution"] = L["dil_nd"].format(why=", ".join(nd))
        elif kind in ("EQUITY", "CONVERSION") and c.get("new_shares") is None:
            g["dilution"] = L["dil_nd"].format(why=", ".join((c.get("blank_reasons") or {}).get("new_shares") or []) or "new_shares")
        elif c.get("new_shares") in (None, "0") or not c.get("ownership"):
            g["dilution"] = L["dil_none"] if c.get("new_shares") in ("0", None) else L["dil_nd"].format(why="ownership")
        else:
            g["dilution"] = L["dil"].format(n=n_(c["new_shares"]), pct=num(c["ownership"]["new_percent_display"], lang))
        tb = c.get("terms_by_origin") or {}
        parts = ([L["assume"].format(h=_term_names(tb["hypothetical"], lang))] if tb.get("hypothetical") else []) + ([L["unknown_terms"].format(u=_term_names(tb["unknown"], lang))] if tb.get("unknown") else [])
        g["assumptions"] = L["sep"].join(parts) or L["assume_none"]
        fz = []
        if pv:
            dt = F.term(al, {"DEBT": "availability_date", "EQUITY": "settlement_date"}.get(kind, "date"))["value"]
            if dt:
                fz.append(L["date" if kind in ("DEBT", "EQUITY") else "on_date"].format(date=dt))
            acct = F.term(al, "receiving_account")["value"]
            if acct and kind in ("DEBT", "EQUITY"):
                fz.append(L["account"].format(acct=acct))
            gt = pv.get("gate")
            if gt:
                fz.append(L["gate"].format(g=gt.get("text"), state=gt.get("value")))
                if gt.get("unknown"):
                    fz.append(L["gate_unknown"].format(u=", ".join(gt["unknown"])))
            if isinstance(o.get("facility"), dict):
                fz.append(L["facility"].format(f=o["facility"]["id"], c=n_(o["facility"].get("capacity"))))
            if isinstance(o.get("authorization"), dict):
                fz.append(L["auth"].format(n=n_(o["authorization"]["needed"]), a=n_(o["authorization"]["available"])))
            for u in pv.get("unsupported") or []:
                fz.append(L["unsupported"].format(f=u.get("feature") if isinstance(u, dict) else u))
            if pv.get("unknown_terms"):
                fz.append(L["missing"].format(m=_term_names(pv["unknown_terms"], lang)))
        if c.get("after_horizon"):
            fz.append(L["after_h"].format(items="; ".join(f'{x_["date"]} {n_(x_["amount"])}' for x_ in c["after_horizon"])))
        g["feasibility"] = L["sep"].join(fz) or L["na"]
        out[cid] = g
    return out


# R03-48 wf (order §12): every displayed dilution percentage names its denominator, and the cash-per-share effect is shown beside the
# liquidity effect (a larger end cash can still be less cash per share). Read-time only: the comparison result, its digest and the nine
# glance fields are unchanged.
DEN_T = {"en": {"h": "Share denominators and cash per share", "line": "{n} new shares are {p_old} % of the {old} shares before ({n}/{old}) and {p_new} % of the {after} shares after ({n}/{after}); existing holders keep {p_ret} % ({old}/{after}).",
                "cps": "End-of-horizon cash per share: baseline {b} ({bc}/{bs}); this alternative {a} ({ac}/{as_}).", "cps_lower": "Cash per share is lower than the baseline even though the alternative changes the end cash by {dc}.",
                "cps_na": "Cash per share is not shown: {why}.", "unit": "in {mu} per {su}", "rule": "Percentages are rounded half-even to 2 places for display; the ratios in brackets are exact."},
         "fr": {"h": "Dénominateurs des actions et trésorerie par action", "line": "{n} actions nouvelles représentent {p_old}\u00a0% des {old} actions avant ({n}/{old}) et {p_new}\u00a0% des {after} actions après ({n}/{after})\u00a0; les porteurs existants conservent {p_ret}\u00a0% ({old}/{after}).",
                "cps": "Trésorerie par action en fin d’horizon\u00a0: scénario de base {b} ({bc}/{bs})\u00a0; cette option {a} ({ac}/{as_}).", "cps_lower": "La trésorerie par action est inférieure au scénario de base même si l’option modifie la trésorerie finale de {dc}.",
                "cps_na": "La trésorerie par action n’est pas affichée\u00a0: {why}.", "unit": "en {mu} par {su}", "rule": "Les pourcentages sont arrondis au plus proche pair à 2 décimales pour l’affichage\u00a0; les rapports entre parenthèses sont exacts."}}


def share_denominators(res: dict, previews: dict) -> dict:
    """{column id: {...}} exact: new shares over the count before AND over the count after, the retained share, and end-of-horizon cash per
    share for the baseline and the column (Fraction; None with a reason when a count or the cash is not established). Read only."""
    from fractions import Fraction as Fr
    cols = res.get("columns") or []; base = cols[0] if cols else {}; out = {}
    def fr(v):
        if v is None:
            return None
        v = str(v)
        return Fr(int(v.split("/")[0]), int(v.split("/")[1])) if "/" in v else Fr(D(v))
    for c in cols[1:]:
        ow = c.get("ownership")
        if not isinstance(ow, dict) or "retained_exact" not in ow or c.get("new_shares") in (None, "0"):
            continue
        old, after = (fr(x) for x in ow["retained_exact"].split("/")); new = fr(c["new_shares"])
        row = {"new": new, "old": old, "after": after, "new_vs_old": None if old == 0 else new / old, "new_vs_after": new / after, "retained": old / after}
        pv = (previews or {}).get(c.get("id")) or {}; alt = pv.get("_alt") or {}
        try:
            mu = F.money_unit(alt.get("money_unit") or "")[1]; su = F.share_unit(alt.get("share_unit") or "")
        except DeltaRefusal:
            mu = su = None
        bc, bs, ac = fr(base.get("final_cash")), fr(base.get("post_shares")), fr(c.get("final_cash"))
        if None in (mu, su) or bc is None or not bs or ac is None or not after:
            row["cps_why"] = "a share count, the end cash or a unit is not established"
        else:
            k = Fr(mu, su); row.update(cps_base=bc / bs * k, cps_alt=ac / after * k, cash_base=bc, shares_base=bs, cash_alt=ac, unit=(alt.get("money_unit"), alt.get("share_unit")))
        out[c.get("id")] = row
    return out


def denominators_html(lang, res, previews) -> str:
    L = DEN_T["fr" if lang == "fr" else "en"]; rows = share_denominators(res, previews)
    if not rows:
        return ""
    n_ = lambda v: num(F.s(v), lang) if v is not None else "—"  # noqa: E731
    p_ = lambda v: num(F.pct(v), lang) if v is not None else "—"  # noqa: E731
    items = []
    for cid, r_ in rows.items():
        t = L["line"].format(n=n_(r_["new"]), p_old=p_(r_["new_vs_old"]), old=n_(r_["old"]), p_new=p_(r_["new_vs_after"]), after=n_(r_["after"]), p_ret=p_(r_["retained"]))
        if "cps_alt" in r_:
            t += " " + L["cps"].format(b=n_(r_["cps_base"]), bc=n_(r_["cash_base"]), bs=n_(r_["shares_base"]), a=n_(r_["cps_alt"]), ac=n_(r_["cash_alt"]), as_=n_(r_["after"]))
            if r_["cps_alt"] < r_["cps_base"]:
                t += " " + L["cps_lower"].format(dc=n_(r_["cash_alt"] - r_["cash_base"]))
        else:
            t += " " + L["cps_na"].format(why=r_["cps_why"] if lang != "fr" else "un nombre d’actions, la trésorerie finale ou une unité n’est pas établi")
        items.append(f'<li data-denominators="{e(cid)}" data-new-vs-old="{e(F.s(r_["new_vs_old"]) or "")}" data-new-vs-after="{e(F.s(r_["new_vs_after"]))}">{e(t)}</li>')
    return f'<section data-share-denominators="{len(rows)}"><h4>{e(L["h"])}</h4><ul class=c>{"".join(items)}</ul><p class="mut">{e(L["rule"])}</p></section>'


def glance_html(lang, res, previews) -> str:
    L = GL["fr" if lang == "fr" else "en"]; gl = glance(res, previews, lang); cols = res.get("columns") or []
    head = [""] + [c.get("label") or c.get("id") for c in cols]
    rows = [[e(L[k])] + [f'<span data-glance="{e(k)}">{e(gl.get(c.get("id"), {}).get(k, L["na"]))}</span>' for c in cols] for k in GLANCE_FIELDS]
    return (f'<section data-glance-section="1"><h3>{e(L["h"])}</h3><p class="mut">{e(L["lead"])}</p>' + K.table(L["h"], head, rows, numeric_from=9)
            + denominators_html(lang, res, previews) + f'<p role="note" data-not-guaranteed="1">{e(L["not_guaranteed"])}</p></section>')


def previews_for(alts: list) -> dict:
    """{alternative id: financing.preview} for alternative bodies (ids set); an alternative whose preview refuses is left out (its column says why)."""
    out = {}
    for a in alts:
        try:
            out[a.get("id")] = dict(F.preview(a), _alt=a)
        except DeltaRefusal:
            continue
    return out


# R03-45 ze (order §16): the conversion case of a financing alternative column, in the six words the funding plans use (derived; the
# comparison result and its digest are unchanged). Debt conversion only: currency conversion is a separate calendar rule (FX notes).
FIN_CASE_W = {"en": {"CONVERSION_BLOCKED": "conversion blocked: the share count cannot be established under the stated rules",
                     "CONVERSION_TERMS_MISSING": "conversion terms missing: the conversion cannot be calculated", "SHARES_UNRESOLVED": "shares unresolved: the count after the issue is not established",
                     "ZERO_ISSUED": "zero shares issued under the stated terms", "SUPPORTED_CONVERSION": "conversion under the stated terms", "NO_CONVERSION_REQUESTED": "no conversion requested"},
              "fr": {"CONVERSION_BLOCKED": "conversion bloquée\u00a0: le nombre d’actions ne peut pas être établi selon les règles indiquées",
                     "CONVERSION_TERMS_MISSING": "modalités de conversion manquantes\u00a0: la conversion ne peut pas être calculée", "SHARES_UNRESOLVED": "actions non résolues\u00a0: le nombre après l’émission n’est pas établi",
                     "ZERO_ISSUED": "aucune action émise selon les modalités indiquées", "SUPPORTED_CONVERSION": "conversion selon les modalités indiquées", "NO_CONVERSION_REQUESTED": "aucune conversion demandée"}}
_FIN_CASE_SHOWN = ("CONVERSION_BLOCKED", "CONVERSION_TERMS_MISSING", "SHARES_UNRESOLVED", "ZERO_ISSUED")
_TERM_FIELDS = ("conversion_price", "conversion_rate_per_1000", "original_principal", "issue_price", "gross_proceeds", "existing_shares")


def fin_case(c) -> str | None:
    """One of fcontrol.CONVERSION_CASES for a CONVERSION or EQUITY column of a financing comparison (None for other kinds)."""
    k = (c or {}).get("kind")
    if k not in ("CONVERSION", "EQUITY"):
        return None
    why = (c.get("blank_reasons") or {}).get("new_shares") or []
    if share_nd(c) or "fractional_share_policy" in why:
        return "CONVERSION_BLOCKED" if k == "CONVERSION" else "SHARES_UNRESOLVED"
    if why or c.get("new_shares") is None:
        return ("CONVERSION_TERMS_MISSING" if any(f in _TERM_FIELDS for f in why) or not why else "CONVERSION_BLOCKED") if k == "CONVERSION" else "SHARES_UNRESOLVED"
    if k == "EQUITY":
        return "NO_CONVERSION_REQUESTED"
    return "ZERO_ISSUED" if str(c.get("new_shares")) in ("0", "0.0") else "SUPPORTED_CONVERSION"


def compare_html(lang, res, pid, sc, alts_q, units=None, previews=None):
    cols = res["columns"]; head = [""] + [c["label"] + ("" if not c.get("basis_mismatch") else " ⚠") for c in cols]

    def row(label, fn):
        return [e(label)] + [fn(c) for c in cols]
    cash = [row(x("status", lang), lambda c: e(stl(c.get("status"), lang)) if not c.get("refused") else f'<span class="una">{e(c["refused"]["reason"])}</span>'),
            row(x("first", lang), lambda c: e(f'{c["first_unmet_date"]["date"]}: {num(c["first_unmet_date"]["due"], lang)} {x("due", lang)}, {num(c["first_unmet_date"]["shortfall"], lang)} {x("short", lang)}') if c.get("first_unmet_date") else "—")]
    pays = sorted({p for c in cols for p in (c.get("cash_after_payments") or {})})
    for p in pays:
        cash.append(row(f'{x("after_pay", lang)} {p}', lambda c, p=p: e(num(((c.get("cash_after_payments") or {}).get(p) or {}).get("eligible_cash_after"), lang)) if ((c.get("cash_after_payments") or {}).get(p) or {}).get("eligible_cash_after") is not None else (f'<span class="una">{e(x("short", lang))} {e(num(((c.get("cash_after_payments") or {}).get(p) or {}).get("shortfall"), lang))}</span>' if (c.get("cash_after_payments") or {}).get(p) else "—")))
    hr = lambda v: "—" if v is None else (f'<span class="una">{e(x("short", lang))} {e(num(str(-__import__("decimal").Decimal(v)), lang))}</span>' if __import__("decimal").Decimal(v) < 0 else e(num(v, lang)))
    cash += [row(x("headroom", lang), lambda c: hr(c.get("min_headroom"))), row(x("final", lang), lambda c: e(num(c.get("final_cash"), lang))), row(x("arith", lang), lambda c: e(num(c.get("final_arithmetic_balance"), lang))), row(x("fees", lang), lambda c: e(num(c.get("fees"), lang))),
             row(x("obl", lang), lambda c: e("; ".join(f'{o["date"]} {num(o["amount"], lang)}' for o in c.get("future_obligations") or []) or "—")), row(x("after_h", lang), lambda c: e("; ".join(f'{o["date"]} {num(o["amount"], lang)}' for o in c.get("after_horizon") or []) or "—"))]
    units = units or {}; L_ = _ND["fr" if lang == "fr" else "en"]
    mill = all(u == "millions of shares" for u in units.values())             # R03-43 xb: the row labels say "(millions)" only when every column is in millions
    lab = lambda k: x(k, lang) if mill else x(k, lang).split(" (")[0]          # noqa: E731
    su = lambda c: "" if mill or not units.get(c.get("id")) else f' {e(units[c["id"]])}'   # noqa: E731
    nd = lambda c, f: (f'<span class="una" data-shares-not-determined="{e(c.get("id") or "")}">{e(L_[0])} ({e(L_[1])}{e(L_[6])}{e(", ".join(share_nd(c)))})</span>' if share_nd(c) else f(c))   # noqa: E731
    cs_ = lambda c: (f'<br><span class="una" data-conversion-case="{e(fin_case(c))}">{e(FIN_CASE_W["fr" if lang == "fr" else "en"][fin_case(c)])}</span>' if fin_case(c) in _FIN_CASE_SHOWN else "")   # noqa: E731  R03-45 ze (§16)
    own = [row(lab("new_sh"), lambda c: nd(c, lambda c: e(num(c.get("new_shares"), lang)) + su(c) if c.get("new_shares") is not None else f'<span class="mut">{e(x("blank", lang))} {e(", ".join((c.get("blank_reasons") or {}).get("new_shares") or []))}</span>') + cs_(c)),
           row(lab("post_sh"), lambda c: nd(c, lambda c: e(num(c.get("post_shares"), lang)) + (su(c) if c.get("post_shares") is not None else (f' <span class="mut">{e(x("blank", lang))} {e(", ".join((c.get("blank_reasons") or {}).get("post_shares") or []))}</span>' if (c.get("blank_reasons") or {}).get("post_shares") else "")))),
           row(x("kept", lang), lambda c: nd(c, lambda c: e(f'{c["ownership"]["retained_exact"]} = {num(c["ownership"]["retained_percent_display"], lang)} %') if c.get("ownership") else "—")),
           row(x("newfrac", lang), lambda c: nd(c, lambda c: e(f'{c["ownership"]["new_exact"]} = {num(c["ownership"]["new_percent_display"], lang)} %') if c.get("ownership") else "—"))]
    terms = [row(x("terms", lang), lambda c: V.a("/project/financing", lang, c["label"], pid=pid, alt=c["id"]) if c["id"] != "BASELINE" else "—"), row(x("terms_src", lang), lambda c: e(_term_names((c.get("terms_by_origin") or {}).get("source") or [], lang) or "—")), row(x("terms_hyp", lang), lambda c: e(_term_names((c.get("terms_by_origin") or {}).get("hypothetical") or [], lang) or "—")), row(x("terms_unk", lang), lambda c: e(_term_names((c.get("terms_by_origin") or {}).get("unknown") or [], lang) or "—"))]
    b = res["basis"]
    out = [f'<p>{e(x("basis", lang))}{_frtypo.colon(lang)} {e(b.get("currency"))} · {e(b.get("unit"))} · {e(b.get("entity") or "—")} · → {e(b.get("horizon_end") or "—")} · {e(num(b.get("opening_cash"), lang))} · {e(num(b.get("opening_shares"), lang))} ({e(b.get("share_class") or "—")})</p>']
    if not res["comparable"]:
        out.append(f'<p class="una" role="status">{e(x("no_diff", lang))} ' + "; ".join(f'{e(z["id"])}: {e(", ".join(z.get("mismatch") or []) or (z.get("refused") or {}).get("reason", ""))}' for z in res["no_difference_reason"]) + "</p>")
    out.append(f'<section><h3>{e(x("cash", lang))}</h3>' + K.table(x("cash", lang), head, cash, numeric_from=1) + "</section>")
    out.append(f'<section><h3>{e(x("own", lang))}</h3>' + K.table(x("own", lang), head, own, numeric_from=1) + f'<p class="mut">{e(x("claims_not", lang))}</p></section>')
    out.append(f'<section><h3>{e(x("terms", lang))}</h3>' + K.table(x("terms", lang), head, terms, numeric_from=9) + "</section>")
    if previews is not None:                                                  # R03-45 ze (order §15)
        out.append(glance_html(lang, res, previews))
    links = " · ".join(V.a("/project/financing/trace", lang, f'{x("trace", lang)}{_frtypo.colon(lang)} {c["label"]}', pid=pid, sc=sc, alts=(c["id"] if c["id"] != "BASELINE" else "")) for c in cols if c.get("first_unmet_date"))
    if links:
        out.append(f"<p>{links}</p>")
    out.append(tech(lang, f'<p class="mut">comparable={e(res["comparable"])} · result_digest={e(res["result_digest"])} · differences={e(json.dumps(res["differences_vs_baseline"]))}</p>'))
    return "".join(out)


def _pinned_previews(desk, refs) -> dict:
    """Previews of the alternative revisions a saved comparison pinned (an unreadable record is left out)."""
    st = R.ResearchStore(desk.root); alts = []
    for a in refs or []:
        try:
            alts.append(F._alt_body(st.get(a["id"], a.get("rev"))))
        except (DeltaRefusal, KeyError, TypeError):
            continue
    return previews_for(alts)


def v_compare(desk, lang, q, csrf, flash=None):
    rec = _rec(desk, q); pid = rec["id"]; st = R.ResearchStore(desk.root); out = [_links(lang, pid, alt=q1(q, "alt"), cmp=q1(q, "cmp"))]
    cmp_id = q1(q, "cmp")
    if cmp_id:
        c = st.get(cmp_id, int(q1(q, "rev")) if q1(q, "rev").isdecimal() else None); state = F.comparison_state(desk, c); rp = F.replay_comparison(desk, c)
        out.append(_fx_note(desk, lang, pid, c["body"]["calendar"]))                       # R03-42 wa (R0341-FX-01): a saved comparison on an undeclared quotation
        out.append(f'<section><h2>{e(c["name"])} (v{c["revision"]})</h2><p class="{"mut" if state["state"] == "CURRENT" else "una"}" role="status">{e(x("cur" if state["state"] == "CURRENT" else "stale", lang))}</p>'
                   f'<p>{e(x("replay", lang))}{_frtypo.colon(lang)} <b>{e(x("reproduced" if rp["status"] == "REPRODUCED" else "not_reproduced", lang))}</b></p>' + compare_html(lang, c["body"]["result"], pid, c["body"]["calendar"]["id"], ",".join(a["id"] for a in c["body"]["alternatives"]), units=share_units(desk, c["body"]["alternatives"]), previews=_pinned_previews(desk, c["body"]["alternatives"]))
                   + f'<p>{V.a("/project/financing/brief", lang, x("brief", lang), pid=pid, cmp=c["id"])} · {V.a("/project/financing/links", lang, x("links", lang), pid=pid, cmp=c["id"])} · {V.a("/project/financing/recovery", lang, x("recovery", lang), pid=pid, sc=c["body"]["calendar"]["id"], opts=",".join(a["id"] for a in c["body"]["alternatives"]))}</p>'
                   + tech(lang, f'<pre style="white-space:pre-wrap">{e(json.dumps({"state": state, "pinned": {"calendar": c["body"]["calendar"], "alternatives": c["body"]["alternatives"]}, "replay": rp}, indent=1))}</pre>') + "</section>")
    cals = _cals(desk, rec); alts = _alts(desk, pid); sel = set(q1(q, "alts").split(","))
    if cals and alts:
        sc = q1(q, "sc") or cals[-1]["id"]
        form = (V.hid("pid", pid) + f'<label>{e(x("pick_cal", lang))}<select name="sc">' + "".join(f'<option value="{K.esc_exact(c["id"])}"{" selected" if c["id"] == sc else ""}>{e(c["name"])}</option>' for c in cals) + "</select></label>"
                + f'<fieldset><legend>{e(x("pick_alts", lang))}</legend>' + "".join(f'<label><input type="checkbox" name="a" value="{K.esc_exact(a["id"])}"{" checked" if a["id"] in sel else ""}> {e(a["name"])}</label>' for a in alts) + "</fieldset>")
        out.append(f'<section><h2>{e(x("cmp_h", lang))}</h2>' + V.fm("/project/financing/compare", lang, form, csrf, button=x("cmp_btn", lang), method="get") + "</section>")
        chosen = [a for a in (q.get("a") or []) if a] if isinstance(q.get("a"), list) else []
        if chosen and not q1(q, "alts"):
            return ("redirect", K.href("/project/financing/compare", lang, {"pid": pid, "sc": sc, "alts": ",".join(chosen[:F.MAX_ALTERNATIVES])}))
        if q1(q, "alts") and not cmp_id:
            sa = _sel_alts(desk, q); cal_rec = st.history(sc)[-1]
            res = F.compare(_cal_body(cal_rec), [F._alt_body(r) for r in sa], question=rec["body"]["question"])
            out.append(_fx_note(desk, lang, pid, {"id": cal_rec["id"], "rev": cal_rec["revision"]}))
            save = V.fm("/project/financing/compare/save", lang, V.hid("pid", pid) + V.hid("sc", sc) + V.hid("alts", q1(q, "alts")) + V.hid("result_digest", res["result_digest"]) + f'<div class="grid"><label>{e(x("cmp_name", lang))}<input name="name" required></label><label>{e(x("company", lang))}<input name="company"></label></div>', csrf, button=x("save_cmp", lang))
            out.append(f'<section><h2>{e(x("compare", lang))}</h2>{compare_html(lang, res, pid, sc, q1(q, "alts"), units={r_["id"]: (r_["body"] or {}).get("share_unit") or "millions of shares" for r_ in sa}, previews=previews_for([F._alt_body(r) for r in sa]))}{save}</section>')
    saved = [c for c in st.current("FIN_COMPARISON") if c["body"].get("project") == pid]
    if saved:
        out.append(f'<section><h2>{e(x("saved_cmps", lang))}</h2><ul class=c>' + "".join(f'<li>{V.a("/project/financing/compare", lang, c["name"], pid=pid, cmp=c["id"])} — {e(x("cur" if F.comparison_state(desk, c)["state"] == "CURRENT" else "stale", lang))}</li>' for c in saved) + "</ul></section>")
    return shell(lang, x("compare", lang), "".join(out) + _back(lang, pid), q, flash=flash)


def _fx_row(x_, lang) -> str:
    """R03-49 wx: a replayed plan's rates (or why its amounts are withheld) and its first unpaid payment, on the received-package page."""
    if not x_.get("fx"):
        return ""
    from v9.delta import fxsurface as FXS
    fu = x_.get("first_unpaid"); fr_ = lang == "fr"
    fus = ((f'premier paiement non couvert\u00a0: {fu["id"]} le {fu["date"]}, impayé {V.num(fu["unpaid"], lang)}' if fr_ else f'first unmet payment: {fu["id"]} on {fu["date"]}, unpaid {V.num(fu["unpaid"], lang)}') if fu else "")
    return (f'<br><small data-plan-fx="{e(x_["fx"]["state"])}">{e(("taux de change" + chr(160) + ": " if fr_ else "exchange rates: ") + FXS.short(x_["fx"], lang))}</small>'
            + (f'<br><small data-plan-first-unpaid="{e(fu["id"])}" data-plan-unpaid="{e(fu["unpaid"])}">{e(fus)}</small>' if fu else ""))


def _fx_note(desk, lang, pid, ref) -> str:
    """R03-42 wa (R0341-FX-01): the shared undeclared-quotation disclosure for the calendar a comparison uses (empty otherwise)."""
    from v9.delta import fxdisclose as FXD
    try:
        r = R.ResearchStore(desk.root).get((ref or {}).get("id"), (ref or {}).get("rev"))
    except (DeltaRefusal, TypeError):
        return ""
    return FXD.note_html(r["body"], lang, name=r["name"], href=K.href("/project/calendar", lang, {"pid": pid, "sc": r["id"], "rev": r["revision"]}))


# ---------------------------------------------------------------- trace
def v_trace(desk, lang, q, csrf, flash=None):
    rec = _rec(desk, q); pid = rec["id"]; st = R.ResearchStore(desk.root); out = [_links(lang, pid)]
    cals = _cals(desk, rec); sc = q1(q, "sc") or (cals[-1]["id"] if cals else "")
    if not sc:
        return shell(lang, x("trace", lang), "".join(out) + _back(lang, pid), q, flash=flash)
    alts = [F._alt_body(r) for r in _sel_alts(desk, q)]
    out.append(_fx_note(desk, lang, pid, {"id": sc, "rev": st.history(sc)[-1]["revision"]}))   # R03-44 yc (XF1-PAYCAL-ACCT-CCY-01): every result surface
    t = F.payment_trace(_cal_body(st.history(sc)[-1]), alts, q1(q, "pay") or None)
    if t["state"] == "NO_FAILED_PAYMENT":
        out.append(f'<p>{e(stl("HOLDS", lang))}</p>')
    else:
        p = t["payment"]
        out.append(f'<section><h2>{e(x("tr_h", lang))}{_frtypo.colon(lang)} {e(p["label"] or p["id"])} — {e(p["date"])}</h2><ul class=c><li>{e(x("obligation", lang))}{_frtypo.colon(lang)} <b>{e(num(p["obligation"], lang))}</b></li><li>{e(x("paid", lang))}{_frtypo.colon(lang)} {e(num(p["paid"], lang))}</li><li>{e(x("short", lang))}{_frtypo.colon(lang)} <b class="una">{e(num(p["shortfall"], lang))}</b></li><li>{e(x("aggregate", lang))}{_frtypo.colon(lang)} {e(num(t["aggregate_before"], lang))}</li></ul>'
                   + K.table(x("elig", lang), [x("account", lang), "", x("amount", lang)], [[e(r_["label"] or r_["account"]), e(r_.get("entity") or ""), e(num(r_["balance"], lang))] for r_ in t["eligible_before"]], numeric_from=2)
                   + K.table(x("excluded", lang), [x("account", lang), "", x("amount", lang), x("why", lang)], [[e(r_["label"] or r_["account"]), e(r_.get("entity") or ""), e(num(r_["balance"], lang)), e(rsn(r_["reason"], lang) + (" — " + (r_.get("ref") or "") if r_.get("ref") else ""))] for r_ in t["excluded"]], numeric_from=9)
                   + (f'<p>{e(x("later", lang))}{_frtypo.colon(lang)} ' + "; ".join(f'{e(z["date"])} {e(num(z["amount"], lang))}' for z in t["after_this_payment"]) + "</p>" if t["after_this_payment"] else "")
                   + (f'<p class="una">{e(x("excl", lang))}{_frtypo.colon(lang)} ' + "; ".join(e(rsn(z["reason"], lang)) for z in t["branch"]["excluded_receipts"]) + "</p>" if t["branch"]["excluded_receipts"] else "")
                   + (f'<p class="una">{e(x("late", lang))}{_frtypo.colon(lang)} ' + "; ".join(f'{e(z["date"])} {e(num(z["amount"], lang))}' for z in t["branch"]["late_receipts"]) + "</p>" if t["branch"]["late_receipts"] else "")
                   + tech(lang, f'<p class="mut">{e(x("input", lang))}{_frtypo.colon(lang)} {e(t["input_digest"])} · result {e(t["result_digest"])} · {e(t["engine"])}</p><p class="mut">{e(t["statement"])}</p>') + "</section>")
    out.append(f'<p>{V.a("/project/financing/recovery", lang, x("recovery", lang), pid=pid, sc=sc, tgt=(t.get("payment") or {}).get("id"))}</p>')
    return shell(lang, x("trace", lang), "".join(out) + _back(lang, pid), q, flash=flash)


# ---------------------------------------------------------------- recovery and witnesses
def v_recovery(desk, lang, q, csrf, flash=None):
    rec = _rec(desk, q); pid = rec["id"]; st = R.ResearchStore(desk.root); out = [_links(lang, pid)]
    cals = _cals(desk, rec); alts = _alts(desk, pid); sc = q1(q, "sc") or (cals[-1]["id"] if cals else ""); sel = [s_ for s_ in q1(q, "opts").split(",") if s_]
    if cals and alts:
        cal = _cal_body(st.history(sc)[-1]); pays = [i["id"] for i in cal["items"] if i["kind"] == "payment"]
        out.append(_fx_note(desk, lang, pid, {"id": sc, "rev": st.history(sc)[-1]["revision"]}))        # R03-44 yc (XF1-PAYCAL-ACCT-CCY-01)
        form = (V.hid("pid", pid) + f'<label>{e(x("cal", lang))}<select name="sc">' + "".join(f'<option value="{K.esc_exact(c["id"])}"{" selected" if c["id"] == sc else ""}>{e(c["name"])}</option>' for c in cals) + "</select></label>"
                + f'<label>{e(x("target", lang))}<select name="tgt"><option value="">{e(x("whole", lang))}</option>' + "".join(f'<option{" selected" if q1(q, "tgt") == p else ""}>{e(p)}</option>' for p in pays) + "</select></label>"
                + f'<fieldset><legend>{e(x("options", lang))}</legend>' + "".join(f'<label><input type="checkbox" name="o" value="{K.esc_exact(a["id"])}"{" checked" if a["id"] in sel else ""}> {e(a["name"])}</label>' for a in alts) + "</fieldset>")
        out.append(f'<section><h2>{e(x("rec_h", lang))}</h2>' + V.fm("/project/financing/recovery", lang, form, csrf, button=x("rec_btn", lang), method="get") + "</section>")
        chosen = q.get("o") if isinstance(q.get("o"), list) else []
        if chosen and not sel:
            return ("redirect", K.href("/project/financing/recovery", lang, {"pid": pid, "sc": sc, "tgt": q1(q, "tgt"), "opts": ",".join(chosen[:F.MAX_OPTIONS])}))
        if sel:
            recs = [st.history(i)[-1] for i in sel]; res = F.recovery(cal, [F._alt_body(r) for r in recs], target=q1(q, "tgt") or None)
            names = {r["id"]: r["name"] for r in recs}
            sm = "".join(f'<li><b>{e(" + ".join(names.get(i, i) for i in s_["set"]))}</b> — {e(x("restores" if s_["restores_whole_horizon"] else "not_restores", lang))}</li>' for s_ in res["smallest_sets_horizon"]) or f"<li>—</li>"
            rows = [[e(" + ".join(names.get(i, i) for i in r_["set"]) or "∅"), e(stl(r_["status"], lang) if r_["status"] != "INFEASIBLE" else x("infeasible", lang)), e(rsn(r_["reason"]["reason"], lang) + (": " + r_["reason"]["detail"] if lang != "fr" else "") if r_.get("reason") else (num(r_.get("target_shortfall"), lang) if r_.get("target_shortfall") else "")), e("✓" if r_.get("meets") else "")] for r_ in res["rows"]]
            joint = ""
            for s_ in res["smallest_sets"]:
                if len(s_) == 2 and all(not r_["meets"] for r_ in res["rows"] if r_["set"] in ([s_[0]], [s_[1]])):
                    joint = f'<p role="status">{e(x("joint", lang))}</p>'
            wforms = "".join(V.fm("/project/financing/witness/save", lang, V.hid("pid", pid) + V.hid("sc", sc) + V.hid("opts", ",".join(sel)) + V.hid("tgt", q1(q, "tgt")) + V.hid("set", ",".join(s_)), csrf, button=f'{x("witness", lang)}{_frtypo.colon(lang)} {" + ".join(names.get(i, i) for i in s_)}') for s_ in res["smallest_sets"])
            out.append(f'<section><h2>{e(x("smallest", lang))}</h2><p class="mut">{e(res["claim_text"])} · {e(res["evaluated"])} / {e(res["total_sets"])} · {e(x("infeasible", lang))}{_frtypo.colon(lang)} {e(res["infeasible"])}</p><ul class=c>{sm}</ul>{joint}{wforms}'
                       + f'<p>{e(x("universe", lang))}{_frtypo.colon(lang)} {e(", ".join(names.get(i, i) for i in res["universe"]))}</p>' + (f'<p>{e(x("excluded_opts", lang))}{_frtypo.colon(lang)} ' + "; ".join(f'{e(names.get(z["id"], z["id"]))} ({e(rsn(z["reason"], lang))})' for z in res["excluded"]) + "</p>" if res["excluded"] else "")
                       + K.table(x("rows", lang), ["", x("result", lang), x("why", lang), x("target", lang)], rows, numeric_from=9) + "</section>")
    ws = [w_ for w_ in st.current("WITNESS") if w_["body"].get("project") == pid]
    if ws:
        out.append(f'<section><h2>{e(x("w_saved", lang))}</h2><ul class=c>' + "".join(f'<li>{e(w_["name"])} — {e(x("w_replay", lang))}{_frtypo.colon(lang)} <b>{e(x("reproduced" if F.replay_witness(desk, w_)["status"] == "REPRODUCED" else "not_reproduced", lang))}</b> · {V.a("/project/calendar", lang, x("cal", lang), pid=pid, sc=w_["body"]["witness_calendar"]["id"])}</li>' for w_ in ws) + "</ul></section>")
    return shell(lang, x("recovery", lang), "".join(out) + _back(lang, pid), q, flash=flash)


# ---------------------------------------------------------------- brief (W8) and its private print export (R6)
def _brief_for(desk, c):
    st = R.ResearchStore(desk.root); b = c["body"]; alts = [F._alt_body(st.get(a["id"], a["rev"])) for a in b["alternatives"]]
    return RB.compose_financing(b["result"], project=b.get("project"), comparison={"id": c["id"], "rev": c["revision"]}, alternatives=alts, calendar=b["calendar"])


def brief_html(lang, br, *, printable=False):
    groups = [("QUESTION", "QUESTION"), ("INPUT", "INPUT"), ("SOURCE", "SOURCE"), ("CALCULATION", "CALCULATION"), ("UNKNOWN", "UNKNOWN"), ("NEXT_SOURCE", "NEXT_SOURCE"), ("LIMIT", "LIMIT")]
    head = {"en": {"QUESTION": "Question", "INPUT": "Hypothetical inputs and basis", "SOURCE": "Terms from a source", "CALCULATION": "Results (each from the saved comparison)", "UNKNOWN": "Unknowns", "NEXT_SOURCE": "Next source question", "LIMIT": "Limits"},
            "fr": {"QUESTION": "Question", "INPUT": "Hypothèses et base", "SOURCE": "Modalités sourcées", "CALCULATION": "Résultats (chacun tiré de la comparaison enregistrée)", "UNKNOWN": "Inconnues", "NEXT_SOURCE": "Prochaine question documentaire", "LIMIT": "Limites"}}["fr" if lang == "fr" else "en"]
    out = []
    for g, _k in groups:
        cs = [c for c in br["claims"] if c["kind"] == g]
        if cs:
            out.append(f'<section><h2>{e(head[g])}</h2><ul class=c>' + "".join(f'<li id="{e(c["id"])}">{e(c["fr" if lang == "fr" else "en"])}' + ("" if printable else f' <span class="mut">[{e(c["id"])}]</span>') + "</li>" for c in cs) + "</ul></section>")
    return "".join(out)


def v_brief(desk, lang, q, csrf, flash=None):
    rec = _rec(desk, q); pid = rec["id"]; st = R.ResearchStore(desk.root); out = [_links(lang, pid, cmp=q1(q, "cmp"))]
    cmps = [c for c in st.current("FIN_COMPARISON") if c["body"].get("project") == pid]
    if not q1(q, "cmp"):
        out.append("<ul class=c>" + "".join(f'<li>{V.a("/project/financing/brief", lang, c["name"], pid=pid, cmp=c["id"])}</li>' for c in cmps) + "</ul>" if cmps else f'<p>{e(x("none", lang))}</p>')
        return shell(lang, x("b_h", lang), "".join(out) + _back(lang, pid), q, flash=flash)
    c = st.get(q1(q, "cmp")); br = _brief_for(desk, c); par = RB.parity(br)
    out.append(_fx_note(desk, lang, pid, c["body"].get("calendar")))                   # R03-44 yc (XF1-PAYCAL-ACCT-CCY-01): the compared calendar's notes
    out.append(f'<p class="mut">{e(c["name"])} · {e(x("parity", lang)) if par["state"] == "PARITY" else "EN/FR ≠"}</p>' + read_corrections(lang, c["body"]["result"]["columns"], share_units(desk, c["body"]["alternatives"])) + brief_html(lang, br))
    out.append(f'<p>{V.a("/project/financing/brief.html", lang, x("b_exp", lang), pid=pid, cmp=c["id"])} · {V.a("/project/financing/brief.json", lang, x("b_json", lang), pid=pid, cmp=c["id"])} · {V.a("/project/financing/compare", lang, x("compare", lang), pid=pid, cmp=c["id"])}</p>')
    out.append(V.fm("/project/financing/brief/save", lang, V.hid("pid", pid) + V.hid("cmp", c["id"]) + V.hid("brief_digest", br["brief_digest"]), csrf, button=x("b_save", lang)))
    saved = [b for b in st.records("NOTE") if b["body"].get("schema") == "yuclaw.financing-brief-ref/1" and b["body"].get("comparison", {}).get("id") == c["id"]]
    if saved:
        items = []
        for i, b in enumerate(saved):
            d = ""
            if i:
                cd = RB.classify_diff(RB.compare_briefs(saved[i - 1]["body"]["brief"], b["body"]["brief"]))
                d = " — " + ("financial change" if cd["financial_change"] else ("source-only change" if cd["source_only_change"] else ("language-only change" if cd["language_only_change"] else "no change")))
            items.append(f'<li>{e(b["id"])} v{e(b["revision"])} · {e(b["body"]["brief"]["brief_digest"][:12])}{e(d)}</li>')
        out.append(f'<section><h2>{e(x("b_versions", lang))}</h2><ul class=c>{"".join(items)}</ul></section>')
    out.append(tech(lang, f'<p class="mut">brief_digest={e(br["brief_digest"])} · result_digest={e(br["result_digest"])} · parity={e(par["state"])}</p>'))
    return shell(lang, x("b_h", lang), "".join(out) + _back(lang, pid), q, flash=flash)


STANDALONE_CSP = "default-src 'none'; style-src 'unsafe-inline'; img-src 'none'; base-uri 'none'; form-action 'none'"   # R03-17a: a downloaded brief carries its own policy


def brief_export(desk, q, fmt):
    lang = "fr" if q1(q, "lang") == "fr" else "en"; c = R.ResearchStore(desk.root).get(q1(q, "cmp")); br = _brief_for(desk, c)
    from v9.delta import fxdisclose as FXD
    try:                                                                      # R03-44 yc (XF1-PAYCAL-ACCT-CCY-01): the compared calendar's read-time notes go with
        cr_ = R.ResearchStore(desk.root).get(c["body"]["calendar"]["id"], c["body"]["calendar"].get("rev"))  # the exported brief (outside the brief and its digest)
    except (DeltaRefusal, KeyError, TypeError):
        cr_ = None
    if fmt == "json":                                                          # R03-44 lead merge: ye's read-time share corrections (R0344-YE-01) and yc's calendar input notes both travel with the export
        cor = corrections_data(c["body"]["result"]["columns"], share_units(desk, c["body"]["alternatives"]))
        rep = FXD.input_notes_report([dict(cr_, kind="SCHEDULE")]) if cr_ else []
        extra = ({"corrections_at_reading": cor} if cor else {}) | ({"calendar_input_notes": rep} if rep else {})
        if extra:                                                                # R03-44 lead (IR44-S1-06): the brief stays whole and self-verifying under "brief";
            extra = {"export": "yuclaw.financing-brief-export-with-reading/1", "brief": br, "read_time": extra,   # read-time notes sit beside it, outside brief_digest
                     "brief_digest_covers": "brief (every key except brief_digest); read_time is derived at reading and is not part of it"}
        return RB.export_financing(extra or br), "application/json", f'{c["id"]}_financing_brief.json'
    cols = br["claims"]; css = "body{font:15px/1.5 serif;max-width:900px;margin:0 auto;padding:16px}table{border-collapse:collapse}td,th{border:1px solid #999;padding:4px 8px}.num{text-align:right}"
    res = c["body"]["result"]
    cash = "".join(f'<tr><th scope="row">{e(col["label"])} ({e(col["id"])})</th><td>{e(stl(col.get("status"), lang))}</td><td class="num">{e((col.get("first_unmet_date") or {}).get("date") or "—")}</td><td class="num">{e(num((col.get("first_unmet_date") or {}).get("shortfall"), lang))}</td><td class="num">{e(num(col.get("final_cash"), lang))}</td></tr>' for col in res["columns"])
    units = share_units(desk, c["body"]["alternatives"]); mill = all(u == "millions of shares" for u in units.values()); L_ = _ND["fr" if lang == "fr" else "en"]   # R03-43 xb
    ndc = lambda col: f'<td class="una" colspan="4" data-shares-not-determined="{e(col.get("id") or "")}">{e(L_[0])} ({e(L_[1])}{e(L_[6])}{e(", ".join(share_nd(col)))})</td>'   # noqa: E731
    sh = "".join(f'<tr><th scope="row">{e(col["label"])} ({e(col["id"])})' + ("" if mill or not units.get(col["id"]) else f' <span class="mut">{e(L_[2].format(unit=units[col["id"]]))}</span>') + "</th>"
                 + (ndc(col) if share_nd(col) else f'<td class="num">{e(num(col.get("new_shares"), lang))}</td><td class="num">{e(num(col.get("post_shares"), lang))}</td><td class="num">{e((col.get("ownership") or {}).get("retained_exact") or "—")}</td><td class="num">{e(num((col.get("ownership") or {}).get("retained_percent_display"), lang))}</td>') + "</tr>" for col in res["columns"])
    hd = {"en": ("Cash", "Alternative", "Outcome", "First unmet date", "Shortfall", "Final cash", "Shares", "New shares (m)", "Shares after (m)", "Existing share of count", "Display %", "Draft research, private export. Not a recommendation; ownership ratios are not returns. Source documents are referenced, not included."),
          "fr": ("Trésorerie", "Option", "Résultat", "Première date non couverte", "Manque", "Trésorerie finale", "Actions", "Actions nouvelles (M)", "Actions après (M)", "Part des actions existantes", "% affiché", "Recherche provisoire, export privé. Pas une recommandation\u00a0; les ratios de détention ne sont pas des rendements. Les documents sources sont référencés, pas inclus.")}["fr" if lang == "fr" else "en"]
    if not mill:
        hd = hd[:7] + tuple(h_.split(" (")[0] for h_ in hd[7:9]) + hd[9:]
    html_ = (f'<!doctype html><html lang="{lang}"><head><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="{STANDALONE_CSP}"><meta name="referrer" content="no-referrer"><title>{e(c["name"])}</title><style>{css}</style></head><body><h1>{e(c["name"])}</h1><p>{e(hd[11])}</p>'
             f'<h2>{e(hd[0])}</h2><table><thead><tr><th scope="col">{e(hd[1])}</th><th scope="col">{e(hd[2])}</th><th scope="col">{e(hd[3])}</th><th scope="col">{e(hd[4])}</th><th scope="col">{e(hd[5])}</th></tr></thead><tbody>{cash}</tbody></table>'
             f'<h2>{e(hd[6])}</h2><table><thead><tr><th scope="col">{e(hd[1])}</th><th scope="col">{e(hd[7])}</th><th scope="col">{e(hd[8])}</th><th scope="col">{e(hd[9])}</th><th scope="col">{e(hd[10])}</th></tr></thead><tbody>{sh}</tbody></table>'
             + (FXD.note_html(cr_["body"], lang, name=cr_["name"]) if cr_ else "") + read_corrections(lang, res["columns"], units) + brief_html(lang, br, printable=True) + f'<p>brief {e(br["brief_digest"])} · result {e(br["result_digest"])} · {e(br["review"])} · owner acceptance: {e(br["owner_acceptance"])}</p></body></html>')
    from v9.delta import ppackage as PP
    if R.authority_fields(br) or PP._sanitize_paths(br):
        raise DeltaRefusal("BRIEF_EXPORT", "refused")
    return html_.encode("utf-8"), "text/html; charset=utf-8", f'{c["id"]}_financing_brief_{lang}.html'


# ---------------------------------------------------------------- fund links (W7)
def v_links(desk, lang, q, csrf, flash=None):
    rec = _rec(desk, q); pid = rec["id"]; st = R.ResearchStore(desk.root); out = [_links(lang, pid, cmp=q1(q, "cmp"))]
    cmps = [c for c in st.current("FIN_COMPARISON") if c["body"].get("project") == pid]
    if not q1(q, "cmp"):
        out.append("<ul class=c>" + "".join(f'<li>{V.a("/project/financing/links", lang, c["name"], pid=pid, cmp=c["id"])}</li>' for c in cmps) + "</ul>")
        return shell(lang, x("links", lang), "".join(out) + _back(lang, pid), q, flash=flash)
    c = st.get(q1(q, "cmp")); lk = F.etf_links(desk, c); etf = q1(q, "etf")
    if lk["state"] != "OK":
        out.append(f'<p class="una">{e(lk.get("note") or lk["state"])}</p>')
        return shell(lang, x("links", lang), "".join(out) + _back(lang, pid), q, flash=flash)
    rows = [r_ for r_ in lk["rows"] if not etf or r_["etf"] == etf]
    trs = [[V.a("/project/financing/links", lang, r_["etf"], pid=pid, cmp=c["id"], etf=r_["etf"]), e(BASES["fr" if lang == "fr" else "en"].get(r_["basis"], r_["basis"])), e(r_.get("as_of") or "—"), e(r_.get("line") or "—"), e(num(r_.get("weight"), lang) if r_.get("weight") else "—"),
            e(LINK["fr" if lang == "fr" else "en"].get(r_["state"], r_["state"])), e(({"COMPLETE": ("complete table", "tableau complet"), "PARTIAL": ("partial table", "tableau partiel")}.get(r_.get("completeness"), ("—", "—"))[lang == "fr"]) + ((f' · shown {num(r_.get("shown_total"), lang)} %, not shown {num(r_.get("not_shown"), lang)} %' if lang != "fr" else f' · montré {num(r_.get("shown_total"), lang)} %, non montré {num(r_.get("not_shown"), lang)} %') if r_.get("completeness") == "PARTIAL" else ""))] for r_ in rows]
    out.append(f'<section><h2>{e(x("l_h", lang))}{_frtypo.colon(lang)} {e(lk["listing"])}</h2>' + (K.table(x("l_h", lang), [x("fund", lang), x("basisc", lang), x("snapshot", lang), x("line", lang), x("weight", lang), x("link", lang), x("coverage", lang)], trs, numeric_from=9) if trs else f'<p>{e(x("l_none", lang))}</p>')
               + f'<p class="una">{e((wd("nc_dates", lang) + ", ".join(lk["dates"])) if len(lk["dates"]) > 1 else wd("nc_bases", lang))}</p><ul class="c mut">' + "".join(f"<li>{e(wd(f'b{i}', lang))}</li>" for i in range(4)) + "</ul></section>")
    out.append(f'<section><h2>{e(x("cond", lang))}</h2><ul class=c>' + "".join(f'<li>{e(cd["label"])}: {e(stl(cd["status"], lang))}' + (f' · {e(x("first", lang))} {e(cd["first_unmet_date"])}' if cd["first_unmet_date"] else "") + (f' · {e(x("new_sh", lang))} {e(num(cd["new_shares"], lang))}' if cd.get("new_shares") not in (None, "0") else "") + "</li>" for cd in lk["condition"]) + "</ul>"
               + f'<p>{V.a("/project/financing/compare", lang, x("compare", lang), pid=pid, cmp=c["id"], etf=etf)} · {V.a("/project/financing/links", lang, x("links", lang), pid=pid, cmp=c["id"], etf=etf)}</p></section>')
    out.append(tech(lang, f'<p class="mut">catalog {e(lk["catalog_digest"])} · issuer {e(lk["issuer_key"])} · dates {e(", ".join(lk["dates"]))}</p>'))
    return shell(lang, x("links", lang), "".join(out) + _back(lang, pid), q, flash=flash)


# ---------------------------------------------------------------- dependency map (R3)
# R03-44 yj (YJ-FINMAP-01): financing.dependency_map's fixed English reasons and rule (built at each request) shown in French on the French page
MAP_FR = {"this brief was composed from this comparison": "cette note a été composée à partir de cette comparaison",
          "this comparison pins this alternative revision": "cette comparaison épingle cette révision de l'option",
          "this comparison pins this calendar revision": "cette comparaison épingle cette révision du calendrier",
          "this source term cites this context binding as its reference": "cette modalité sourcée cite ce contexte source comme référence",
          "this support packet was prepared for this record": "ce dossier d'appui a été préparé pour cet enregistrement",
          "this witness selects this alternative revision": "ce témoin choisit cette révision de l'option",
          "every edge is a stored dependency; nothing is linked because two records share a ticker or a label":
              "chaque lien est une dépendance enregistrée ; rien n'est lié parce que deux enregistrements partagent un symbole ou un libellé"}


CTX_LABELS = {"reporting_entity": ("reporting entity", "entité déclarante"), "consolidation": ("consolidation", "consolidation"), "measure": ("measure", "mesure"),
              "currency": ("currency", "devise"), "scale": ("scale", "échelle"), "sign_convention": ("sign convention", "convention de signe"),
              "period_kind": ("period type", "type de période"), "measurement_date": ("measurement date", "date de mesure"), "duration_start": ("period start", "début de période"),
              "duration_end": ("period end", "fin de période"), "payment_bucket": ("payment bucket", "tranche de paiement"), "concept": ("concept", "concept")}   # R03-48 lead (s27)


def v_map(desk, lang, q, csrf, flash=None):
    rec = _rec(desk, q); pid = rec["id"]; m = F.dependency_map(desk, pid); out = [_links(lang, pid)]
    cf = lambda ks: ", ".join(CTX_LABELS[k][lang == "fr"] if k in CTX_LABELS else k.replace("_", " ") for k in ks)   # R03-48 lead (s27): field names, not keys

    def lbl(n):
        if n.get("kind") != "CONTEXT_BINDING":
            return n["label"]
        name = n["label"].split(" — ")[0]
        return f'{name} — ' + (("conflits\u00a0: " if lang == "fr" else "conflicts: ") + (cf(n["conflicts"]) or ("aucun" if lang == "fr" else "none"))) + ("\u00a0; non indiqués\u00a0: " if lang == "fr" else "; not stated: ") + (cf(n["not_stated"]) or "—")
    rows = [[e(lbl(m["nodes"][ed["from"]])), e(lbl(m["nodes"][ed["to"]])), e(MAP_FR.get(ed["why"], ed["why"]) if lang == "fr" else ed["why"])] for ed in m["edges"]]     # R03-44 yj (YJ-FINMAP-01)
    out.append(K.table(x("m_h", lang), [x("m_from", lang), x("m_to", lang), x("m_why", lang)], rows, numeric_from=9) + f'<p class="mut">{e(MAP_FR.get(m["rule"], m["rule"]) if lang == "fr" else m["rule"])}</p>')
    linked = {ed["from"] for ed in m["edges"]} | {ed["to"] for ed in m["edges"]}
    alone = [n for k, n in m["nodes"].items() if k not in linked]
    bind = [n for n in m["nodes"].values() if n.get("kind") == "CONTEXT_BINDING"]
    if bind:
        out.append(f'<section><h2>{e("Contextes enregistrés et leurs champs ouverts" if lang == "fr" else "Saved context bindings and their open fields")}</h2><ul class=c>' + "".join(f"<li>{e(lbl(n))}</li>" for n in bind) + "</ul></section>")
    if alone:
        out.append(f'<p class="mut">{e("Sans dépendance enregistrée : " if lang == "fr" else "No stored dependency yet: ")}' + "; ".join(e(lbl(n)) for n in alone) + "</p>")
    stale = [n for n in m["nodes"].values() if n.get("kind") == "FIN_COMPARISON" and n.get("state") == "STALE"]
    if stale:
        out.append(f'<p class="una">{e(x("stale", lang))}{_frtypo.colon(lang)} ' + ", ".join(e(n["label"]) for n in stale) + "</p>")
    return shell(lang, x("m_h", lang), "".join(out) + _back(lang, pid), q, flash=flash)


# ---------------------------------------------------------------- import preview (R1)
def v_import(desk, lang, q, csrf, flash=None, result=None, text=""):
    rec = _rec(desk, q); pid = rec["id"]; out = [_links(lang, pid), f'<p>{e(x("i_lead", lang))}</p>']
    out.append(V.fm("/project/financing/import/preview", lang, V.hid("pid", pid) + f'<label>{e(x("i_fmt", lang))}<select name="fmt"><option>json</option><option{" selected" if q1(q, "fmt") == "csv" else ""}>csv</option></select></label><label>{e(x("i_text", lang))}<textarea name="text" rows="10" style="width:100%">{K.esc_exact(text)}</textarea></label>', csrf, button=x("i_btn", lang)))
    if result is not None:
        if result["state"] == "REFUSED":
            out.append(f'<section><h2 class="una">{e(x("i_prob", lang))}</h2><ul class=c>' + "".join(f'<li><b>{e(p["field"])}</b>: {e(p["reason"])}</li>' for p in result["problems"]) + "</ul></section>")
        else:
            out.append("".join(f'<section><h3>{e(p_["id"])}</h3>' + K.table(x("terms", lang), [x("field", lang), x("value", lang), x("unit", lang), x("origin", lang)], [[_tk(t["field"], lang), e(t["value"]), e(t["unit"] or ""), origin_badge(t["origin"], lang)] for t in p_["interpreted"]], numeric_from=9) + "</section>" for p_ in result["previews"]))
            out.append(V.fm("/project/financing/import/save", lang, V.hid("pid", pid) + V.hid("fmt", q1(q, "fmt") or "json") + f'<textarea name="text" hidden>{K.esc_exact(text)}</textarea>', csrf, button=x("i_save", lang)))
    return shell(lang, x("i_h", lang), "".join(out) + _back(lang, pid), q, flash=flash)


# ---------------------------------------------------------------- source context (W1)
def _raw(desk, sha):
    from v9.delta import srcindex as SI
    op = SI.open_verified(desk.root, sha)
    if not op or op.get("raw") is None:
        raise DeltaRefusal("CONTEXT_LOCATOR", "that document is not in this desk's archive; nothing was proposed")
    return op["raw"]


def _request(q) -> dict:
    req = {}
    if q1(q, "rq_ent"):
        req["entity"] = {"name": q1(q, "rq_ent"), "consolidation": q1(q, "rq_cons") or "CONSOLIDATED"}
        if q1(q, "rq_cons") == "ENTITY_SPECIFIC":
            req["entity"]["member"] = q1(q, "rq_ent")
    if q1(q, "rq_cur"):
        req["currency"] = q1(q, "rq_cur").upper()
    if q1(q, "rq_end"):
        req["period"] = {"type": q1(q, "rq_per") or "POINT", "end": q1(q, "rq_end")} | ({"start": q1(q, "rq_start")} if q1(q, "rq_start") else {})
    if q1(q, "rq_bucket"):
        req["payment_bucket"] = q1(q, "rq_bucket")
    return req


def check_for(desk, q):
    st = R.ResearchStore(desk.root); b = st.get(q1(q, "cb")); raw = _raw(desk, b["body"]["locator"]["doc_sha256"])
    return CB.check(b["body"], _request(q), raw, cite_value=q1(q, "rq_val") or None, cite_unit=q1(q, "rq_unit") or None, quote=q1(q, "rq_quote") or None)


FSTATE = {"en": {"SUPPORTED": "supported", "CONFLICT": "conflict", "NOT_CHECKED": "not checked", "MAPPING_REQUIRED": "not checked: needs an explicit entity mapping", "NOT_REQUESTED": "not requested", "NOT_STATED": "not stated", "ONE_VALUE": "stated", "ALTERNATIVES": "several stated: choose one", "ASSUMED": "your assumption", "CHOSEN_FROM_ALTERNATIVES": "chosen among stated alternatives", "ALTERNATIVES_NOT_CHOSEN": "alternatives, none chosen"},
          "fr": {"SUPPORTED": "confirmé", "CONFLICT": "conflit", "NOT_CHECKED": "non vérifié", "MAPPING_REQUIRED": "non vérifié : une correspondance explicite d'entité est nécessaire", "NOT_REQUESTED": "non demandé", "NOT_STATED": "non indiqué", "ONE_VALUE": "indiqué", "ALTERNATIVES": "plusieurs indiqués : choisissez", "ASSUMED": "votre hypothèse", "CHOSEN_FROM_ALTERNATIVES": "choisi parmi les variantes indiquées", "ALTERNATIVES_NOT_CHOSEN": "variantes, aucune choisie"}}


def fs(k, lang):
    return FSTATE["fr" if lang == "fr" else "en"].get(k, k)


def v_context(desk, lang, q, csrf, flash=None):
    rec = _rec(desk, q); pid = rec["id"]; st = R.ResearchStore(desk.root); out = [_links(lang, pid), f'<p>{e(x("c_lead", lang))}</p>']
    sha = q1(q, "sha"); tb, tr, tc = q1(q, "tbl"), q1(q, "trw"), q1(q, "tcl")
    out.append(V.fm("/project/context", lang, V.hid("pid", pid) + f'<div class="grid"><label>{e(x("c_doc", lang))}<input name="sha" value="{K.esc_exact(sha)}" required></label><label>{e(x("c_t", lang))}<input name="tbl" value="{K.esc_exact(tb)}" inputmode="numeric"></label><label>{e(x("c_r", lang))}<input name="trw" value="{K.esc_exact(tr)}" inputmode="numeric"></label><label>{e(x("c_c", lang))}<input name="tcl" value="{K.esc_exact(tc)}" inputmode="numeric"></label></div>', csrf, button=x("c_btn", lang), method="prg"))
    if sha and tb.isdecimal() and tr.isdecimal() and tc.isdecimal() and not q1(q, "cb"):
        p = CB.propose(_raw(desk, sha), int(tb), int(tr), int(tc)); rows = []; choose = []
        for f in CB.FIELDS:
            pf = p["fields"][f]
            cands = "; ".join(f'{wd(c_["value"], lang)} ({wd(c_["origin"], lang)}: {c_["where"]}' + (f' — “{c_["quote"]}”' if c_.get("quote") else "") + ")" for c_ in pf["candidates"])
            rows.append([e(f), e(fs(pf["state"], lang)), e(wd(pf.get("value"), lang) if pf.get("value") else ", ".join(pf.get("values") or []) or "—"), e(cands or "—")])
            if pf["state"] == "ALTERNATIVES":
                choose.append(f'<label>{e(f)}<select name="ch_{f}"><option value="">—</option>' + "".join(f'<option>{e(v_)}</option>' for v_ in pf["values"]) + "</select></label>")
            elif pf["state"] in ("NOT_STATED",):
                choose.append(f'<label>{e(x("c_assume", lang))}{_frtypo.colon(lang)} {e(f)}<input name="as_{f}"></label>')
        out.append(f'<section><h2>{e(x("c_fields", lang))}</h2><p>{e(p["locator"].get("row_label") or "")} · {e(" ".join(p["locator"].get("headers") or []))} · {e(p["value"]["raw"])}</p>' + K.table(x("c_fields", lang), [x("field", lang), x("c_state", lang), x("value", lang), x("c_cands", lang)], rows, numeric_from=9)
                   + "".join(f'<p class="mut">{e(n_["label"])}: {e({"LEADING_DASH_ROW_READ_AS_DATA": ("a labelled row of dashes read as a data row (its columns have headers); no dash is given a value", "ligne de tirets étiquetée lue comme une ligne de données (ses colonnes ont des en-têtes) ; aucun tiret ne reçoit de valeur"), "UNCERTAIN_LEADING_DASH_ROW": ("structure uncertain: not read as data", "structure incertaine : non lue comme données")}.get(n_["state"], (n_["state"], n_["state"]))[lang == "fr"])}</p>' for n_ in p["structure"]["structure_notes"])
                   + V.fm("/project/context/save", lang, V.hid("pid", pid) + V.hid("sha", sha) + V.hid("tbl", tb) + V.hid("trw", tr) + V.hid("tcl", tc) + V.hid("proposal_digest", p["proposal_digest"]) + f'<fieldset><legend>{e(x("c_choose", lang))} / {e(x("c_assume", lang))}</legend><div class="grid">{"".join(choose)}</div><label>{e(x("c_map", lang))}<input name="emap" style="width:100%" placeholder="ZZPA-0001=Parent A"></label></fieldset>', csrf, button=x("c_save", lang))
                   + f'<p>{V.a("/project/context", lang, x("cancel", lang), pid=pid)}</p>' + tech(lang, f'<pre style="white-space:pre-wrap">{e(json.dumps(p["structure"], indent=1, ensure_ascii=False))}</pre><p class="mut">{e(p["proposal_digest"])}</p>') + "</section>")
    cb = q1(q, "cb")
    if cb:
        b = st.get(cb, int(q1(q, "rev")) if q1(q, "rev").isdecimal() else None); bf = b["body"]["fields"]
        from v9.delta import evidence_view as _EVF                                    # R03-49 lead (R0349-LEAD-VISIBLE-KEYS-05): field names in words
        rows = [[f'<span data-ctx-field="{e(f)}">{e(_EVF.prop_field(f, lang))}</span>', e(fs(v_.get("state"), lang)), e(wd(v_.get("value"), lang) if v_.get("value") is not None else ", ".join(v_.get("values") or []) or "—"), e(wd(v_.get("origin"), lang)), e("; ".join(str(z) for z in (v_.get("where") or [])) or "; ".join(f'{z["value"]} @ {z["where"]}' for z in v_.get("locations") or []))] for f, v_ in bf.items()]
        out.append(f'<section><h2>{e(b["name"])} (v{b["revision"]})</h2>' + K.table(x("c_fields", lang), [x("field", lang), x("c_state", lang), x("value", lang), x("origin", lang), x("c_cands", lang)], rows, numeric_from=9))
        form = (V.hid("pid", pid) + V.hid("cb", cb) + f'<div class="grid"><label>{e(x("c_req_ent", lang))}<input name="rq_ent" value="{K.esc_exact(q1(q, "rq_ent"))}"></label><label>{e(x("c_cons", lang))}<select name="rq_cons"><option{" selected" if q1(q, "rq_cons") != "ENTITY_SPECIFIC" else ""}>CONSOLIDATED</option><option{" selected" if q1(q, "rq_cons") == "ENTITY_SPECIFIC" else ""}>ENTITY_SPECIFIC</option></select></label>'
                f'<label>{e(x("c_req_cur", lang))}<input name="rq_cur" value="{K.esc_exact(q1(q, "rq_cur"))}"></label><label>{e(x("c_req_per", lang))}<select name="rq_per"><option{" selected" if q1(q, "rq_per") != "DURATION" else ""}>POINT</option><option{" selected" if q1(q, "rq_per") == "DURATION" else ""}>DURATION</option></select></label>'
                f'<label>{e(x("c_req_end", lang))}<input name="rq_end" value="{K.esc_exact(q1(q, "rq_end"))}"></label><label>{e(x("c_req_start", lang))}<input name="rq_start" value="{K.esc_exact(q1(q, "rq_start"))}"></label><label>{e(x("c_req_bucket", lang))}<input name="rq_bucket" value="{K.esc_exact(q1(q, "rq_bucket"))}"></label><label>{e(x("c_req_val", lang))}<input name="rq_val" value="{K.esc_exact(q1(q, "rq_val"))}"></label><label>{e(x("c_req_unit", lang))}<input name="rq_unit" value="{K.esc_exact(q1(q, "rq_unit"))}"></label></div><label>{e(x("c_req_quote", lang))}<input name="rq_quote" value="{K.esc_exact(q1(q, "rq_quote"))}" style="width:100%"></label>')
        out.append(f'<h3>{e(x("c_check", lang))}</h3>' + V.fm("/project/context", lang, form, csrf, button=x("c_chk_btn", lang), method="prg"))
        if any(q1(q, k) for k in ("rq_ent", "rq_cur", "rq_end", "rq_bucket")):
            r_ = check_for(desk, q)
            def _bound(v_):
                b_ = v_.get("bound")
                if isinstance(b_, dict):
                    return " ".join(str(wd(z, lang)) for z in (b_.get("kind"), b_.get("start"), b_.get("end")) if z)
                return "" if b_ is None else str(wd(b_, lang))
            from v9.delta import evidence_view as _EVF                                # R03-49 lead (R0349-LEAD-VISIBLE-KEYS-05)
            crow = [[f'<span data-ctx-field="{e(k)}">{e(_EVF.prop_field(k, lang))}</span>', e(fs(v_["state"], lang)), e((v_.get("why") if lang != "fr" else "") or _bound(v_)), e("; ".join(f'{z["value"]} @ {z["where"]}' for z in v_.get("locations") or []))] for k, v_ in r_["fields"].items()]
            out.append(K.table(x("result", lang), [x("field", lang), x("c_state", lang), x("why", lang), x("c_cands", lang)], crow, numeric_from=9))
            if r_["quantity"]:
                from v9.delta import evidence_view as EVV
                out.append(f'<p>{e(x("value", lang))}{_frtypo.colon(lang)} {e(EVV.X["fr" if lang == "fr" else "en"]["states"].get(r_["quantity"].get("state"), r_["quantity"].get("state")))}' + "".join(f' · {e(EVV.X["fr" if lang == "fr" else "en"]["gap"].get(g_, g_))}' for g_ in (r_["quantity"].get("also") or [])) + "</p>")
            out.append(f'<p class="mut">{e("a check failure is not proof that a real filing number is wrong" if lang != "fr" else "un échec de vérification ne prouve pas qu’un chiffre réel déposé est faux")}</p><p>{V.a("/project/context.json", lang, x("c_json", lang), **{k: q1(q, k) for k in ("pid", "cb", "rq_ent", "rq_cons", "rq_cur", "rq_per", "rq_end", "rq_start", "rq_bucket", "rq_val", "rq_unit", "rq_quote") if q1(q, k)})}</p>' + tech(lang, f'<p class="mut">gaps: {e(", ".join(r_["gaps"]))} · {e(r_["check_digest"])}</p>'))
        out.append(f'<p>{V.a("/project/support", lang, x("support", lang), pid=pid, cb=cb)}</p></section>')
    saved = [b for b in st.current("CONTEXT_BINDING") if b["body"].get("project") == pid]
    if saved:
        out.append(f'<section><h2>{e(x("c_saved", lang))}</h2><ul class=c>' + "".join(f'<li>{V.a("/project/context", lang, b["name"], pid=pid, cb=b["id"])} (v{e(b["revision"])})</li>' for b in saved) + "</ul></section>")
    return shell(lang, x("c_h", lang), "".join(out) + _back(lang, pid), q, flash=flash)


def context_json(desk, q):
    r_ = check_for(desk, q)
    return (json.dumps(r_, indent=1, ensure_ascii=False, default=str) + "\n").encode("utf-8"), "application/json", f'{q1(q, "cb")}_context_check.json'


# ---------------------------------------------------------------- support packets (W6)
def v_support(desk, lang, q, csrf, flash=None):
    rec = _rec(desk, q); pid = rec["id"]; st = R.ResearchStore(desk.root); out = [_links(lang, pid), f'<p>{e(x("s_lead", lang))}</p>']
    alts = _alts(desk, pid); aid = q1(q, "alt"); fld = q1(q, "field")
    if alts:
        form = (V.hid("pid", pid) + f'<label>{e(x("s_from", lang))}<select name="alt">' + "".join(f'<option value="{K.esc_exact(a["id"])}"{" selected" if a["id"] == aid else ""}>{e(a["name"])}</option>' for a in alts) + "</select></label>"
                + f'<div class="grid"><label>{e(x("field", lang))}<input name="field" value="{K.esc_exact(fld)}"></label><label>{e(x("s_val", lang))}<input name="val" value="{K.esc_exact(q1(q, "val"))}"></label><label>{e(x("c_doc", lang))}<input name="sha" value="{K.esc_exact(q1(q, "sha"))}"></label></div><label>{e(x("s_quote", lang))}<input name="quote" value="{K.esc_exact(q1(q, "quote"))}" style="width:100%"></label>')
        out.append(V.fm("/project/support", lang, form, csrf, button=x("s_btn", lang), method="prg"))
    if aid and fld:
        pk = SP.from_term(desk, st.history(aid)[-1], fld, proposed={"value": q1(q, "val"), "origin": "SOURCE" if q1(q, "sha") else "ASSUMPTION"} if q1(q, "val") else None, sha=q1(q, "sha") or None, quote=q1(q, "quote") or None)
        out.append(packet_html(lang, pk) + V.fm("/project/support/save", lang, "".join(V.hid(k, q1(q, k)) for k in ("pid", "alt", "field", "val", "sha", "quote")) + V.hid("packet_digest", pk["packet_digest"]), csrf, button=x("s_save", lang)) + f'<p>{V.a("/project/support", lang, x("cancel", lang), pid=pid)}</p>')
    saved = [s_ for s_ in st.current("SUPPORT_PACKET") if s_["body"].get("project") == pid]
    if saved:
        out.append(f'<section><h2>{e(x("s_saved", lang))}</h2>' + "".join(f'<details><summary>{e(s_["name"])} ({e(s_["id"])})</summary>{packet_html(lang, s_["body"])}</details>' for s_ in saved) + "</section>")
    return shell(lang, x("s_h", lang), "".join(out) + _back(lang, pid), q, flash=flash)


def packet_html(lang, pk):
    ps = pk["passage"]; sub = pk["subject"]; cat = wd(pk["category"], lang); bf_, pr_ = pk["before"] or {}, pk["proposed"] or {}
    org = lambda o: x({"ASSUMPTION": "hyp", "SOURCE": "src", "UNKNOWN": "unk"}[o], lang) if o in ("ASSUMPTION", "SOURCE", "UNKNOWN") else wd(o, lang)
    vv = lambda t_: "—" if not t_ or t_.get("value") is None else f'{wd(t_.get("value"), lang)} ({org(t_.get("origin"))})'
    blocks = (pk.get("if_left_unresolved") or {}).get("blocks") or []
    return (f'<section><h3>{e(sub.get("label") or sub.get("binding"))} · {e(sub["field"])} — {e(cat)}</h3><ul class=c><li>Passage: {e(wd(ps["state"], lang))}' + (f' — “{e(ps.get("quote"))}” (bytes {e(ps.get("byte_start"))}–{e(ps.get("byte_end"))})' if ps.get("byte_start") is not None else "") + "</li>"
            + f'<li>{e("Before" if lang != "fr" else "Avant")}: {e(vv(bf_))}</li><li>{e("Proposed" if lang != "fr" else "Proposé")}: {e(vv(pr_) if pk["proposed"] else "—")}</li>'
            + f'<li>{e("If left unresolved" if lang != "fr" else "Si rien n’est résolu")}: {e((("it blocks " if lang != "fr" else "cela bloque ") + ", ".join(blocks)) if blocks else ("the current value stays as it is" if lang != "fr" else "la valeur actuelle reste telle quelle"))}</li><li>{e("Depends on it" if lang != "fr" else "En dépend")}: {e(", ".join(str(d_["name"]) + " (" + str(d_["record"]) + ")" for d_ in pk.get("dependent_records") or []) or "—")}</li>'
            + f'<li class="mut">{e(wd("authority", lang))}</li></ul>' + tech(lang, f'<pre style="white-space:pre-wrap">{e(json.dumps({k: pk.get(k) for k in ("passage", "before", "proposed", "category", "packet_digest")}, indent=1, ensure_ascii=False))}</pre>') + "</section>")


# ---------------------------------------------------------------- writes
def post(desk, path, form, multi, lang, csrf):
    """All financing writes. Preview and cancel never reach here; a refusal re-renders the page with the user's entries and says nothing was saved."""
    st = R.ResearchStore(desk.root)
    pq = {k: [v] for k, v in form.items() if k != "csrf"}
    if multi.get("feat"):
        pq["feat"] = multi["feat"]
    try:
        rec = P.get(desk, form["pid"]); pid = rec["id"]
        if path == "/project/financing/save":
            parent = st.get(form["alt"]) if form.get("alt") else None
            if parent is not None and form.get("prev_rev") and int(form["prev_rev"]) != parent["revision"]:
                raise DeltaRefusal("PREVIEW_STALE", "this alternative has a newer version; nothing was saved")
            a = alt_from(pq, aid=form.get("alt") or "draft"); pv = F.preview(a)
            if pv["preview_digest"] != form.get("preview_digest"):
                raise DeltaRefusal("PREVIEW_STALE", "this preview no longer matches its inputs; nothing was saved")
            body = {k: v for k, v in a.items() if k != "id"}; r = F.save(desk, body, parent=parent, project=pid, name=a["label"])
            return ("redirect", K.href("/project/financing", lang, {"pid": pid, "alt": r["id"]}))
        if path == "/project/financing/compare/save":
            ids = [i for i in form.get("alts", "").split(",") if i][:F.MAX_ALTERNATIVES]; alt_recs = [st.history(i)[-1] for i in ids]; cal = st.history(form["sc"])[-1]
            res = F.compare(_cal_body(cal), [F._alt_body(r) for r in alt_recs], question=rec["body"]["question"])
            if res["result_digest"] != form.get("result_digest"):
                raise DeltaRefusal("PREVIEW_STALE", "the comparison changed since it was shown; nothing was saved")
            name = R.clean_text(form.get("name"), 160)
            if not name:
                raise DeltaRefusal("FIN_INPUT", "give the comparison a name; nothing was saved")
            c = F.save_comparison(desk, cal, alt_recs, question=rec["body"]["question"], name=name, project=pid)
            if form.get("company", "").strip():
                b = dict(c["body"], company=R.clean_text(form["company"], 20).upper(), listing=R.clean_text(form["company"], 20).upper()); c = st.save("FIN_COMPARISON", b, parent=c, name=c["name"])
            return ("redirect", K.href("/project/financing/compare", lang, {"pid": pid, "cmp": c["id"]}))
        if path == "/project/financing/witness/save":
            ids = [i for i in form.get("opts", "").split(",") if i]; recs = [st.history(i)[-1] for i in ids]; cal = st.history(form["sc"])[-1]
            res = F.recovery(_cal_body(cal), [F._alt_body(r) for r in recs], target=form.get("tgt") or None)
            wt = F.save_witness(desk, cal, recs, res, [i for i in form.get("set", "").split(",") if i], project=pid)
            P.add_member(desk, rec, {"kind": "SCHEDULE", "id": wt["body"]["witness_calendar"]["id"], "rev": wt["body"]["witness_calendar"]["rev"], "label": wt["name"]})
            return ("redirect", K.href("/project/financing/recovery", lang, {"pid": pid, "sc": form["sc"], "opts": form.get("opts", ""), "tgt": form.get("tgt", "")}))
        if path == "/project/financing/brief/save":
            c = st.get(form["cmp"]); br = _brief_for(desk, c)
            if br["brief_digest"] != form.get("brief_digest"):
                raise DeltaRefusal("PREVIEW_STALE", "the brief changed since it was shown; nothing was saved")
            st.save("NOTE", {"schema": "yuclaw.financing-brief-ref/1", "project": pid, "comparison": {"id": c["id"], "rev": c["revision"]}, "brief": br}, name=f'Brief: {c["name"]}')
            return ("redirect", K.href("/project/financing/brief", lang, {"pid": pid, "cmp": c["id"]}))
        if path == "/project/financing/import/preview":
            res = F.import_preview(form.get("text", ""), form.get("fmt", "json"))
            return ("html", 200 if res["state"] != "REFUSED" else 409, v_import(desk, lang, {"pid": [pid], "fmt": [form.get("fmt", "json")]}, csrf, result=res, text=form.get("text", "")))
        if path == "/project/financing/import/save":
            res = F.import_preview(form.get("text", ""), form.get("fmt", "json"))
            if res["state"] != "READY_TO_SAVE_AS_DRAFT":
                return ("html", 409, v_import(desk, lang, {"pid": [pid]}, csrf, result=res, text=form.get("text", "")))
            for a in res["alternatives"]:
                F.save(desk, {k: v for k, v in a.items() if k != "id"} | {"import_id": a["id"]}, project=pid, name=a["label"])
            return ("redirect", K.href("/project/financing", lang, {"pid": pid}))
        if path == "/project/context/save":
            p = CB.propose(_raw(desk, form["sha"]), int(form["tbl"]), int(form["trw"]), int(form["tcl"]))
            if p["proposal_digest"] != form.get("proposal_digest"):
                raise DeltaRefusal("PREVIEW_STALE", "the proposal changed since it was shown; nothing was saved")
            choices = {k[3:]: v for k, v in form.items() if k.startswith("ch_") and v}; assume = {k[3:]: v for k, v in form.items() if k.startswith("as_") and v}
            emap = dict(p_.split("=", 1) for p_ in [z.strip() for z in form.get("emap", "").split(",")] if "=" in p_)
            b = CB.save(desk, CB.draft(p, choices, assume, entity_map=emap), project=pid)
            return ("redirect", K.href("/project/context", lang, {"pid": pid, "cb": b["id"]}))
        if path == "/project/support/save":
            pk = SP.from_term(desk, st.history(form["alt"])[-1], form["field"], proposed={"value": form.get("val"), "origin": "SOURCE" if form.get("sha") else "ASSUMPTION"} if form.get("val") else None, sha=form.get("sha") or None, quote=form.get("quote") or None)
            if pk["packet_digest"] != form.get("packet_digest"):
                raise DeltaRefusal("PREVIEW_STALE", "the packet changed since it was shown; nothing was saved")
            SP.save(desk, pk, project=pid)
            return ("redirect", K.href("/project/support", lang, {"pid": pid}))
        return ("html", 404, b"not found")
    except (DeltaRefusal, ValueError, KeyError, ArithmeticError) as exc:
        from v9.delta import web as _web
        if _web._stored_fault(exc, form):                                       # R03-39 W02: a damaged stored file, not the user's input
            raise
        msg = refusal(exc, lang) if isinstance(exc, DeltaRefusal) else ("Saisie invalide\u00a0: " if lang == "fr" else "Invalid input: ") + str(exc)
        view = {"/project/financing/save": v_financing, "/project/financing/compare/save": v_compare, "/project/financing/witness/save": v_recovery, "/project/financing/brief/save": v_brief, "/project/financing/import/preview": v_import, "/project/financing/import/save": v_import, "/project/context/save": v_context, "/project/support/save": v_support}.get(path)
        if view is None or not form.get("pid"):
            return ("html", 409, V.shell(lang, "YUCLAW", f'<p class="flash" role="alert">{e(msg)}</p>', {}))
        if path == "/project/financing/save":
            pq["mode"] = ["preview"]
            try:
                return ("html", 409, v_financing(desk, lang, pq, csrf, flash=msg))
            except (DeltaRefusal, ValueError, KeyError):
                pq["mode"] = ["new" if not form.get("alt") else "edit"]
        try:
            return ("html", 409, view(desk, lang, pq, csrf, flash=msg))
        except (DeltaRefusal, ValueError, KeyError):
            return ("html", 409, V.shell(lang, "YUCLAW", f'<p class="flash" role="alert">{e(msg)}</p>', {}))


# ---------------------------------------------------------------- Route D: a recipient checks a received package (reads only)
RX = {"en": {"h": "Check a received package", "lead": "Put a received package (.zip) in this desk's folder packages/inbox and, if you have them, your own copies of its source documents in a sub-folder of packages/evidence. This page reads them and writes nothing. Nothing in a package is imported, run or approved.",
             "none": "No package in packages/inbox.", "pkg": "Package", "ev": "Source documents folder", "noev": "none (check without sources)", "btn": "Check", "integrity": "1. Package integrity", "arith": "2. Arithmetic reproduction", "bytes": "3. Source documents supplied", "loc": "4. Locations found", "ctx": "5. Typed context (rechecked here)",
             "row": "Cell", "exported": "Label in the package (not trusted)", "indep": "Rechecked here", "conf": "Conflicts", "unchk": "Not checked", "auth": "Authorship", "local": "Saving anything from it makes a new local draft; no owner decision travels with a package."},
      "fr": {"h": "Vérifier un dossier reçu", "lead": "Placez un dossier reçu (.zip) dans le dossier packages/inbox de ce bureau et, si vous les avez, vos propres copies des documents sources dans un sous-dossier de packages/evidence. Cette page les lit et n'écrit rien. Rien n'est importé, exécuté ni approuvé.",
             "none": "Aucun dossier dans packages/inbox.", "pkg": "Dossier", "ev": "Dossier des documents sources", "noev": "aucun (vérifier sans les sources)", "btn": "Vérifier", "integrity": "1. Intégrité du dossier", "arith": "2. Reproduction des calculs", "bytes": "3. Documents sources fournis", "loc": "4. Emplacements retrouvés", "ctx": "5. Contexte typé (revérifié ici)",
             "row": "Cellule", "exported": "Étiquette du dossier (non fiable)", "indep": "Revérifié ici", "conf": "Conflits", "unchk": "Non vérifié", "auth": "Auteur", "local": "Enregistrer quoi que ce soit en fait un nouveau brouillon local ; aucune décision du propriétaire ne voyage avec un dossier."}}
VSTATE = {"en": {"SELF_CONSISTENT": "self-consistent (hashes match; not a signature)", "REFUSED": "refused", "REPRODUCED": "reproduced", "NOT_REPRODUCED": "not reproduced", "NONE_ATTACHED": "none supplied", "COMPLETE": "all supplied", "INCOMPLETE": "some supplied", "MISMATCH": "a file does not match", "NO_REQUIREMENTS": "nothing required",
                 "NOT_CHECKED": "not checked", "ALL_LOCATED": "all found", "LOCATOR_MISMATCH": "a location does not match", "MATCHED": "matches the source", "CONFLICT": "conflicts with the source", "PARTLY_CHECKED": "partly checked", "NOT_IN_THIS_PACKAGE_FORMAT": "not in this package format", "NO_CONTEXT_REQUIREMENTS": "no context requirement"},
          "fr": {"SELF_CONSISTENT": "cohérent (empreintes conformes ; pas une signature)", "REFUSED": "refusé", "REPRODUCED": "reproduit", "NOT_REPRODUCED": "non reproduit", "NONE_ATTACHED": "aucun fourni", "COMPLETE": "tous fournis", "INCOMPLETE": "en partie fournis", "MISMATCH": "un fichier ne correspond pas", "NO_REQUIREMENTS": "rien de requis",
                 "NOT_CHECKED": "non vérifié", "ALL_LOCATED": "tous retrouvés", "LOCATOR_MISMATCH": "un emplacement ne correspond pas", "MATCHED": "conforme à la source", "CONFLICT": "en conflit avec la source", "PARTLY_CHECKED": "vérifié en partie", "NOT_IN_THIS_PACKAGE_FORMAT": "absent de ce format", "NO_CONTEXT_REQUIREMENTS": "aucune exigence de contexte"}}


RX["en"].update({"plans": "6. Funding plans replayed", "assoc": "7. Citation contexts", "author": "Author's result (an assertion)", "recipient": "Rechecked here on the exact bytes", "plan": "Plan", "claim": "Coverage statement", "lineage": "Fork lineage", "sem": "Required semantics"})
RX["fr"].update({"plans": "6. Plans de financement rejoués", "assoc": "7. Contextes des citations", "author": "Résultat de l'auteur (une affirmation)", "recipient": "Revérifié ici sur les octets exacts", "plan": "Plan", "claim": "Énoncé de couverture", "lineage": "Bifurcation d'origine", "sem": "Sémantiques requises"})
VSTATE["en"].update({"NOT_ALL_REPRODUCIBLE": "not all reproducible here (some records could not be recomputed: see each row)", "NOT_REPRODUCIBLE_HOLDINGS_MISSING": "not reproducible here: the holdings snapshot it used is not in this package",
                     "NOT_REPRODUCIBLE_HOLDINGS_VERSION_NOT_CARRIED": "not reproducible here: the holdings version it used was not carried"})
VSTATE["fr"].update({"NOT_ALL_REPRODUCIBLE": "pas entièrement reproductible ici (certains enregistrements n’ont pas pu être recalculés\u00a0: voir chaque ligne)", "NOT_REPRODUCIBLE_HOLDINGS_MISSING": "non reproductible ici\u00a0: l’instantané des avoirs utilisé n’est pas dans ce dossier",
                     "NOT_REPRODUCIBLE_HOLDINGS_VERSION_NOT_CARRIED": "non reproductible ici\u00a0: la version des avoirs utilisée n’a pas été transmise"})
VSTATE["en"].update({"RECOMPUTED_UNDER_LATER_RULE": "different result under a rule added later (the saved result is what the earlier rule gives)"})
VSTATE["fr"].update({"RECOMPUTED_UNDER_LATER_RULE": "résultat différent selon une règle ajoutée ensuite (le résultat enregistré est celui de la règle antérieure)"})
VSTATE["en"].update({"NOT_CHECKED_HERE": "not checked here (the exact source bytes were not supplied)", "AUTHOR_ASSERTED": "asserted by the author", "SUPPORTED": "supported by the source", "NONE": "none", "LISTED_OBLIGATIONS_COVERED": "listed obligations covered", "NOT_SHOWN": "not shown", "LOCATED": "found"})
VSTATE["fr"].update({"NOT_CHECKED_HERE": "non vérifié ici (les octets sources exacts n'ont pas été fournis)", "AUTHOR_ASSERTED": "affirmé par l'auteur", "SUPPORTED": "étayé par la source", "NONE": "aucun", "LISTED_OBLIGATIONS_COVERED": "obligations listées couvertes", "NOT_SHOWN": "non affiché", "LOCATED": "retrouvé"})


def _rx(k, lang):
    return RX["fr" if lang == "fr" else "en"][k]


def _vs(k, lang):
    return VSTATE["fr" if lang == "fr" else "en"].get(k, k)


RECV_WHY = {"the exact document was not supplied": "le document exact n’a pas été fourni"}      # R03-49 wj (R0349-WJ-RECVFR-01)


def _recv_why(why, lang):
    return RECV_WHY.get(why, why) if (lang == "fr" and why) else why


def _recv_reason(r_, lang) -> str:
    """A replayed plan's claim reason ('CODE:item') in words, as on the plan page (the code stays in data-claim-reasons)."""
    from v9.delta import funding_view as FV_
    code, _, rest = str(r_).partition(":")
    return FV_.wd(code, lang) + (f" — {rest}" if rest else "")


def received_dirs(desk):
    base = desk.root / "packages"; return base / "inbox", base / "evidence"


COLON_FR = "\u00a0:"


def received_scenario_html(lang, r) -> str:
    fr_ = lang == "fr"; w_ = lambda en, f_: e(f_ if fr_ else en)
    if r["result"] == "REFUSED":
        return f'<section data-scenario-package="REFUSED" role="alert"><h2>{w_("Scenario package", "Dossier de scénario")}</h2><p class="flash" data-refusal="{e(r.get("code") or "")}">{w_("Refused, nothing was calculated", "Refusé, rien n’a été calculé")}{COLON_FR if fr_ else ":"} {e(K.units_text(r["reason"], lang) if not fr_ else K.refusal_plain(DeltaRefusal(r.get("code") or "PACKAGE_INVALID", r["reason"]), lang))}</p></section>'
    lab = dict({k: v[1 if fr_ else 0] for k, v in K.ROW.items()}, hurdle_operating_cash=K.t("hurdle", lang), hurdle_gap=K.t("gap", lang)); dm = r["dimensions"]; sc = r["scenario"]
    rows = [[f'{e(y)} · {e(lab[k].replace(" (m)", "").replace(" (M)", ""))}', f'<span data-figure="{e(y)}|{e(k)}|{e(str(v))}">{e(num(v, lang))}</span>'] for y, f_ in r["figures"].items() for k, v in f_.items() if v is not None]
    flat = lambda a, p="": [x_ for k, v in a.items() for x_ in (flat(v, f"{p}{k}.") if isinstance(v, dict) else [[f"<code>{e(p + k)}</code>", e(json.dumps(v, ensure_ascii=False) if isinstance(v, (list, bool)) else v)]]) if v not in (None, "", {}, [])]
    return (f'<section data-scenario-package="{e(r["result"])}"><h2>{w_("Scenario package", "Dossier de scénario")}: {e(sc["name"])} v{e(str(sc["version"]))}</h2><p><b>{w_("Recalculated here: the saved result is reproduced", "Recalculé ici : le résultat enregistré est reproduit") if r["result"] == "REPRODUCED" else w_("Recalculated here: the saved result is NOT reproduced", "Recalculé ici : le résultat enregistré n’est PAS reproduit")}</b></p>'
            f'<p class="mut" data-authenticity="UNSIGNED">{w_("Unsigned: the hashes show that the package is consistent with itself; they do not show who made it or what they intended.", "Non signé : les empreintes montrent que le dossier est cohérent avec lui-même ; elles n’indiquent ni qui l’a fait ni dans quelle intention.")}</p>'
            f'<p class="mut">{e(r["entity"])} · {w_("unit", "unité")}: {e(r["unit"])} ({dm["money_scale"]:,} {e(dm["currency"])} / {dm["share_scale"]:,} {w_("shares", "actions")}) · <code>{e(sc["schema"])}</code> · {w_("case", "dossier")} v{e(str(r["case"]["version"]))}, {e(str(r["case"]["as_of"]))}, {e(r["case"]["digest"][:12])} · {w_("draft, not an approval", "brouillon, pas une approbation")}</p>'
            + K.table(w_("Results", "Résultats"), [K.t("item", lang), ""], rows) + K.table(w_("Assumptions entered by the sender", "Hypothèses saisies par l’expéditeur"), [K.t("item", lang), ""], flat(r["assumptions"])) + "</section>")


# R03-43 xe (order §09): the four separate results of one recipient check (ppackage.four_results), each with what it does NOT establish
FOUR = {"en": {"h": "Four separate results", "lead": "Each answers a different question; one does not imply another. A result here is about this package as it was made, not about the sender's project today.",
               "integrity": "Integrity", "arithmetic": "Arithmetic agreement", "chronology": "Chronology", "semantic": "Semantic interpretation", "what": "Result", "not": "Not established by this result",
               "SELF_CONSISTENT": "self-consistent: every carried part matches its hash (unsigned)", "REFUSED": "refused: nothing was read", "NOT_RUN": "not run (the package was refused)",
               "REPRODUCED": "reproduced: the stored results follow from the stored inputs", "NOT_REPRODUCED": "NOT reproduced: at least one stored result does not follow from its stored inputs", "PARTLY_REPRODUCIBLE": "partly reproducible: some saved records could not be recomputed here",
               "RECOMPUTED_UNDER_LATER_RULE": "reproduced under the rule it was saved with; a later rule gives a different result",
               "AS_OF_CHECKPOINT": "as of the sender's checkpoint {ck}: a saved point, not a current result", "AS_OF_EXPORT": "as of the moment the sender exported it: not a current result",
               "cutoff": "project cutoff", "nocutoff": "no cutoff stated", "check": "sender's source check (an assertion, not rechecked)", "partial": "partial: the sender declared excluded records",
               "SOURCE_READING_CONFLICT": "a supplied source contradicts a reading in the package", "LATER_RULE_DIFFERS": "a rule added later reads a saved record differently",
               "NO_SOURCE_READINGS_TO_CHECK": "read under the rules the package declares; it carries no source reading to recheck", "READINGS_CHECKED_HERE": "read under the declared rules; the source readings were rechecked here on the exact bytes",
               "READINGS_NOT_CHECKED_HERE": "read under the declared rules; the source readings were NOT rechecked here (supply the exact source bytes)",
               "n_integrity": "who made the package, and whether anything was left out that the manifest does not declare", "n_arithmetic": "that the inputs are true, complete or current",
               "n_chronology": "that the results are current: nothing was checked against later sources or later records", "n_semantic": "that each source means what the record reads it as, except where rechecked here; nothing here is an owner review",
               "n_refused": "nothing is established: the package was refused before it was read"},
        "fr": {"h": "Quatre résultats distincts", "lead": "Chacun répond à une question différente\u00a0; l’un n’implique pas l’autre. Un résultat ici porte sur ce dossier tel qu’il a été constitué, pas sur le projet actuel de l’expéditeur.",
               "integrity": "Intégrité", "arithmetic": "Concordance des calculs", "chronology": "Chronologie", "semantic": "Interprétation", "what": "Résultat", "not": "Ce que ce résultat n’établit pas",
               "SELF_CONSISTENT": "cohérent\u00a0: chaque partie transmise correspond à son empreinte (non signé)", "REFUSED": "refusé\u00a0: rien n’a été lu", "NOT_RUN": "non effectué (le dossier a été refusé)",
               "REPRODUCED": "reproduit\u00a0: les résultats enregistrés découlent des données enregistrées", "NOT_REPRODUCED": "NON reproduit\u00a0: au moins un résultat enregistré ne découle pas de ses données", "PARTLY_REPRODUCIBLE": "en partie reproductible\u00a0: certains enregistrements n’ont pas pu être recalculés ici",
               "RECOMPUTED_UNDER_LATER_RULE": "reproduit selon la règle d’enregistrement\u00a0; une règle ultérieure donne un autre résultat",
               "AS_OF_CHECKPOINT": "à la date du point de contrôle {ck} de l’expéditeur\u00a0: un point enregistré, pas un résultat actuel", "AS_OF_EXPORT": "au moment de l’export par l’expéditeur\u00a0: pas un résultat actuel",
               "cutoff": "date limite du projet", "nocutoff": "aucune date limite indiquée", "check": "vérification des sources par l’expéditeur (une affirmation, non revérifiée)", "partial": "partiel\u00a0: l’expéditeur a déclaré des enregistrements exclus",
               "SOURCE_READING_CONFLICT": "une source fournie contredit une lecture du dossier", "LATER_RULE_DIFFERS": "une règle ajoutée ensuite lit autrement un enregistrement",
               "NO_SOURCE_READINGS_TO_CHECK": "lu selon les règles déclarées par le dossier\u00a0; aucune lecture de source à revérifier", "READINGS_CHECKED_HERE": "lu selon les règles déclarées\u00a0; les lectures des sources ont été revérifiées ici sur les octets exacts",
               "READINGS_NOT_CHECKED_HERE": "lu selon les règles déclarées\u00a0; les lectures des sources n’ont PAS été revérifiées ici (fournissez les octets exacts des sources)",
               "n_integrity": "qui a constitué le dossier, ni si quelque chose a été omis sans être déclaré", "n_arithmetic": "que les données sont exactes, complètes ou actuelles",
               "n_chronology": "que les résultats sont actuels\u00a0: rien n’a été comparé à des sources ou enregistrements ultérieurs", "n_semantic": "que chaque source dit ce que l’enregistrement en retient, sauf revérification ici\u00a0; rien ici n’est une revue du propriétaire",
               "n_refused": "rien n’est établi\u00a0: le dossier a été refusé avant toute lecture"}}


def four_results_html(lang, fr4) -> str:
    L = FOUR["fr" if lang == "fr" else "en"]; rows = []
    for k in ("integrity", "arithmetic", "chronology", "semantic"):
        x = fr4.get(k) or {"state": "NOT_RUN"}; st = x["state"]; txt = L.get(st, st).replace("{ck}", str(x.get("checkpoint") or ""))
        extra = []
        if k == "integrity" and x.get("completeness") == "PARTIAL":
            extra.append(L["partial"])
        if k == "chronology" and st != "NOT_RUN":
            extra.append(f'{L["cutoff"]}{chr(160) if lang == "fr" else ""}: {x["cutoff"]}' if x.get("cutoff") else L["nocutoff"])
            if x.get("sender_source_check_at"):
                extra.append(f'{L["check"]}{chr(160) if lang == "fr" else ""}: {x["sender_source_check_at"]}')
        nt = L["n_refused"] if st in ("REFUSED", "NOT_RUN") else L["n_" + k]
        rows.append([e(L[k]), f'<span data-result="{e(k)}" data-state="{e(st)}"><b>{e(txt)}</b></span>' + "".join(f"<br><small>{e(y)}</small>" for y in extra), e(nt)])
    return f'<section data-four-results="1"><h2>{e(L["h"])}</h2><p>{e(L["lead"])}</p>' + K.table(L["h"], ["", L["what"], L["not"]], rows, numeric_from=9) + "</section>"


def _missing_fr(d_) -> str:
    """R03-42 wi (R0342-WI-09): a project member absent from the package and not declared excluded, in French."""
    return f"{d_['key']}\u00a0: un membre du projet qui n’est pas dans ce dossier et n’est pas déclaré exclu\u00a0; rien n’a été calculé à partir de lui"


def received_cited(pkg, evdir, sha, lang, back) -> str:
    """R03-43 xh: a file cited by a text carried in this package, shown from the reader's supplied copy with that exact hash. Only hashes the
    carried texts cite are opened; nothing is imported or saved."""
    from v9.delta import content_review as CR_, content_review_view as CRV, package_sources as PS, ppackage as PP
    r_ = PP.verify3(pkg.read_bytes(), evdir); rows = [x_ for x_ in (r_.get("drafts16") or {}).get("rows") or [] if x_.get("kind") == "CONTENT_ITEM"]
    cited = [(x_, s_) for x_ in rows for s_ in x_.get("sources") or [] if s_.get("sha256") == sha]
    if not cited:
        raise DeltaRefusal("CONTENT_SOURCE_NOT_CITED", "no text in this package cites a source with that hash")
    f_ = PS.scan_dir(evdir)["files"].get(sha); L = "fr" if lang == "fr" else "en"
    return f'<h2>{e(CRV.t("src_h", lang))}</h2>' + CRV.cited_html(lang, cited[0][0]["title"][L], cited[0][1]["document"], sha, f_["raw"] if f_ else None, back)


def v_received(desk, lang, q, csrf, flash=None):
    from v9.delta import ppackage as PP
    inbox, evd = received_dirs(desk); files = sorted(p.name for p in inbox.glob("*.zip") if p.is_file() and not p.is_symlink()) if inbox.is_dir() else []
    evs = sorted(p.name for p in evd.iterdir() if p.is_dir() and not p.is_symlink()) if evd.is_dir() else []
    f = q1(q, "f"); ev = q1(q, "ev"); out = [f'<p>{e(_rx("lead", lang))}</p>']
    if f and f not in files:                                                         # R03-48 lead (R0348-WJ-R-RECEIVED-MISSING): a named package that is not
        nb = "\u00a0"                                                                   # in the inbox was ignored silently (the page said only that the inbox was empty)
        msg = (f"Le dossier «{nb}{f}{nb}» n’est pas dans packages/inbox{nb}; rien n’a été lu ni vérifié." if lang == "fr"
               else f"The package “{f}” is not in packages/inbox; nothing was read or checked.")
        out.append(f'<p role="alert" data-received-missing="1">{e(msg)}</p>')
    missing = bool(f) and f not in files                                             # R03-48 lead (R0348-LEAD-RECEIVED-404, installed journey J14): answered 200;
    if not files:                                                                    # every other record that is not there answers 404 (R03-39 W02 contract)
        out.append(f'<p>{e(_rx("none", lang))}</p>')
        page = K.shell(lang, _rx("h", lang), "projects", "".join(out), q, flash=flash)
        return ("status", 404, page) if missing else page
    form = (f'<label>{e(_rx("pkg", lang))}<select name="f">' + "".join(f'<option{" selected" if n == f else ""}>{e(n)}</option>' for n in files) + "</select></label>"
            + f'<label>{e(_rx("ev", lang))}<select name="ev"><option value="">{e(_rx("noev", lang))}</option>' + "".join(f'<option{" selected" if n == ev else ""}>{e(n)}</option>' for n in evs) + "</select></label>")
    out.append(V.fm("/project/received", lang, form, csrf, button=_rx("btn", lang), method="get"))
    if missing:
        return ("status", 404, K.shell(lang, _rx("h", lang), "projects", "".join(out), q, flash=flash))
    if f in files:
        if ev and ev not in evs:
            raise DeltaRefusal("FIN_INPUT", "unknown evidence folder")
        from v9.delta import scenario_package as SPK
        if q1(q, "src") and ev:                                                     # R03-43 xh: open one cited file of a carried text from the reader's own copies
            return K.shell(lang, _rx("h", lang), "projects", received_cited(inbox / f, evd / ev, q1(q, "src"), lang, K.href("/project/received", lang, {"f": f, "ev": ev})), q, flash=flash)
        if SPK.manifest((inbox / f).read_bytes()) is not None:                        # R03-37 W01: a saved scenario, recalculated here
            return K.shell(lang, _rx("h", lang), "projects", "".join(out) + received_scenario_html(lang, SPK.verify((inbox / f).read_bytes())), q, flash=flash)
        r_ = PP.verify3((inbox / f).read_bytes(), (evd / ev) if ev else None)
        if r_.get("research_preparation"):                                         # R03-23: the exporter's research-preparation status is shown to the recipient
            from v9.delta import prep as PRP
            out.append(PRP.banner_html(lang) + f'<p class="mut" data-preparation-provenance="1">{e("état déclaré par l’exportateur" if lang == "fr" else "status declared by the exporter")}: {e(r_["research_preparation"].get("label") or "")} · {e(r_["research_preparation"].get("set_at") or "")}</p>')
        sec = lambda k, st, extra="": f'<section><h2>{e(_rx(k, lang))}</h2><p><b>{e(_vs(st, lang))}</b>{extra}</p></section>'
        if r_.get("four_results"):                                                 # R03-43 xe: the four separate results first
            out.append(four_results_html(lang, r_["four_results"]))
        out.append(sec("integrity", r_["integrity"]["state"], f' — {e(K.reason_text(r_["integrity"].get("reason") or "", lang))}' if r_["integrity"]["state"] == "REFUSED" else ""))
        part_ = (r_.get("completeness") or {}).get("excluded") or []
        if r_["integrity"]["state"] != "REFUSED" and part_:                           # R03-40 wc: the sender's exclusions, shown to the recipient the same way
            from v9.delta import project_view2 as PV2_
            L_ = "fr" if lang == "fr" else "en"; X_ = PV2_.PKG_X[L_]
            rl = ("Ce dossier est PARTIEL : l’expéditeur a exclu ces enregistrements parce qu’ils ne pouvaient pas être mis en dossier. Ils ne sont pas dans ce dossier, rien n’a été calculé ici à partir d’eux, et le recalcul ci-dessous ne porte que sur les enregistrements transmis."
                  if L_ == "fr" else "This package is PARTIAL: the sender left these records out because they could not be packaged. They are not in this package, nothing was calculated here from them, and the replay below covers the carried records only.")
            out.append(f'<section data-package-completeness="PARTIAL"><h2>{e(X_["ph"])}</h2><p>{e(rl)}</p>' + K.table(X_["ph"], [X_["rec"], X_["state"]], PV2_.exclusion_rows(lang, part_), numeric_from=9) + "</section>")
        if r_["integrity"]["state"] != "REFUSED":
            out.append(sec("arith", r_["arithmetic"]["state"], (f' ({e(PV2_.PKG_X[L_]["carried"])})' if part_ else "") + "".join(f'<br><span class="una"{" data-missing-member=" + chr(34) + e(d_["key"]) + chr(34) if d_.get("code") == "PROJECT_OBJECT_MISSING" else ""}>{e(_missing_fr(d_) if lang == "fr" and d_.get("code") == "PROJECT_OBJECT_MISSING" else (d_.get("what") or d_.get("key")))}</span>' for d_ in r_["arithmetic"]["differences"][:6])))
            out.append(sec("bytes", r_["source_bytes"]["state"], f' ({e(r_["source_bytes"]["attached"])}/{e(r_["source_bytes"]["requirements"])})'))
            out.append(sec("loc", r_["locators"]["state"]))
            rows = [[e(x_["id"]), f'<span data-exported-result="{e(x_.get("exported_result") or "")}">{e(_vs(x_.get("exported_result"), lang) if x_.get("exported_result") else "—")}</span>', f'<b>{e(_vs(x_["context"], lang))}</b>', e(", ".join(x_.get("conflicts") or []) or "—"),
                     e(", ".join(x_.get("not_checked") or []) or (_recv_why(x_.get("why"), lang) or "—"))] for x_ in r_["typed_context"].get("rows") or []]      # R03-49 wj (R0349-WJ-RECVFR-01)
            out.append(f'<section><h2>{e(_rx("ctx", lang))}</h2><p><b>{e(_vs(r_["typed_context"]["state"], lang))}</b></p>' + (K.table(_rx("ctx", lang), [_rx("row", lang), _rx("exported", lang), _rx("indep", lang), _rx("conf", lang), _rx("unchk", lang)], rows, numeric_from=9) if rows else "") + "</section>")
            pl = r_.get("plans") or {}
            if pl.get("rows"):
                fr_ = lang == "fr"; vw = {"CURRENT": "version actuelle" if fr_ else "current version", "HISTORICAL": "version antérieure (transmise car un enregistrement l’utilise)" if fr_ else "earlier version (carried because a saved record uses it)"}
                wsc = lambda x_: ((f'<br><small data-plan-wb-scale="{e(x_["workbook_scale_contract"]["state"])}">' + e(("contrat d’échelle du classeur\u00a0: " if fr_ else "workbook scale contract: ") + {"CONSISTENT": "cohérent, rien n’est converti" if fr_ else "consistent, nothing is converted", "MISMATCH": "INCOHÉRENT\u00a0: refusé" if fr_ else "MISMATCH: refused"}.get(x_["workbook_scale_contract"]["state"], x_["workbook_scale_contract"]["state"])) + "</small>") if x_.get("workbook_scale_contract") else "")
                prow = [[f'<span data-plan-version="{e(x_.get("version") or "CURRENT")}" data-plan-key="{e(x_["plan"])}">{e(x_["plan"])}</span><br><small>{e(vw.get(x_.get("version") or "CURRENT", ""))}</small>'
                         + (f'<br><small data-plan-unit="{e(x_["money_unit"])}">{e(("unité : " if fr_ else "unit: ") + str(x_["money_unit"]))}</small>' if x_.get("money_unit") else "") + wsc(x_) + _fx_row(x_, lang), f'<b data-plan-replay="{e(x_["state"])}">{e(_vs(x_["state"], lang))}</b>', e(_vs(x_.get("claim"), lang)), (f'<span data-claim-reasons="{e(",".join(x_.get("claim_reasons") or []))}">' + e("; ".join(_recv_reason(c_, lang) for c_ in x_.get("claim_reasons") or [])) + "</span>" if x_.get("claim_reasons") else e(x_.get("code") or "—")), e(str(x_.get("actions", "")))] for x_ in pl["rows"]]
                out.append(f'<section><h2>{e(_rx("plans", lang))}</h2><p><b>{e(_vs(pl["state"], lang))}</b></p>' + K.table(_rx("plans", lang), [_rx("plan", lang), _rx("arith", lang), _rx("claim", lang), _rx("unchk", lang), "#"], prow, numeric_from=4) + "</section>")
            from v9.delta.project_view2 import package_source_status
            out.append(package_source_status(lang, r_))
            asc = r_.get("associations") or {}
            if asc.get("rows"):
                arow = [[e(x_["id"]), e(x_.get("fact_id") or ""), f'<span data-author="{e(x_["author_state"])}">{e(_vs("AUTHOR_ASSERTED", lang))}{_frtypo.colon(lang)} {e(_vs(x_["author_state"], lang))}</span>', f'<b data-recipient="{e(x_["recipient_state"])}">{e(_vs(x_["recipient_state"], lang))}</b>', e(", ".join(x_.get("conflicts") or []) or "—")] for x_ in asc["rows"]]
                out.append(f'<section><h2>{e(_rx("assoc", lang))}</h2><p><b>{e(_vs(asc["state"], lang))}</b></p>' + K.table(_rx("assoc", lang), [_rx("row", lang), "fact", _rx("author", lang), _rx("recipient", lang), _rx("conf", lang)], arow, numeric_from=9) + "</section>")
            d16_ = r_.get("drafts16") or {}
            etf_rows = [x_ for x_ in d16_.get("rows") or [] if x_.get("kind") in ("ETF_HOLDINGS", "COMPANY_LINK", "ETF_RETURN_COMPARISON")]
            if etf_rows:                                                                # R03-26 W01-W03: ETF drafts recomputed here from the carried records
                out.append(received_etf_html(lang, d16_, etf_rows))
            other = [x_ for x_ in d16_.get("rows") or [] if x_.get("kind") in ("SENSITIVITY", "SOURCE_REVISION") or x_.get("what") in ("FUNDING_BRIEF", "FINANCING_TERMS")]   # R03-49 wd: saved financing terms
            if other:                                                                   # R03-27 W06 d: bounded runs and revisions recomputed here (state only; nothing accepted)
                out.append(received_runs_html(lang, other))
            from v9.delta import events_view as EVN                                       # R03-37 W04
            out.append(EVN.received_html(lang, [x_ for x_ in d16_.get("rows") or [] if x_.get("kind") == "DATED_EVIDENCE"]))
            crows = [x_ for x_ in d16_.get("rows") or [] if x_.get("kind") in ("CONTENT_ITEM", "CONTENT_RECEIPT")]
            if crows:                                                                   # R03-37 W03: reviewed texts and their decision receipts (history only)
                from v9.delta import content_review_view as CRV                          # R03-43 xh: a supplied copy of a cited file opens by its hash
                out.append(CRV.received_html(lang, crows, (lambda sha: K.href("/project/received", lang, {"f": f, "ev": ev, "src": sha})) if ev else None))
            ds = r_.get("derived_searches") or {}
            if ds.get("rows"):                                                          # R03-28 W02 d: bounded inverse searches rerun on their carried source version
                out.append(received_searches_html(lang, ds))
            if (r_.get("lineage") or {}).get("forked_from"):
                lf = r_["lineage"]["forked_from"]; out.append(f'<section><h2>{e(_rx("lineage", lang))}</h2><p data-lineage="{e(lf.get("txn") or "")}">{e(lf.get("checkpoint") or "")} v{e(str(lf.get("checkpoint_rev") or ""))} · {e(lf.get("fork_state") or "")} · {e(str(len(lf.get("id_map") or {})))} ids</p></section>')
        out.append(f'<p class="mut">{e(_rx("auth", lang))}{chr(160) if lang == "fr" else ""}: {e(K.authenticity_text(r_["authenticity"], lang))}</p><p class="mut">{e(_rx("local", lang))}</p>' + tech(lang, f'<pre style="white-space:pre-wrap">{e(json.dumps(r_, indent=1, ensure_ascii=False, default=str)[:20000])}</pre>'))
    return K.shell(lang, _rx("h", lang), "projects", "".join(out), q, flash=flash)


RUNW = {"en": {"SENSITIVITY": "bounded sensitivity run", "SOURCE_REVISION": "source revision", "FUNDING_BRIEF": "saved plan brief", "FINANCING_TERMS": "saved financing terms", "new_shares_at": "new shares at {p}", "not_determined": "not determined (never counted as 0)", "potential": "potential maximum", "unbounded": "unbounded", "plan": "plan version", "CURRENT": "current", "HISTORICAL": "earlier version (carried)",
                "first": "first payment not made in full when due", "covered": "every listed payment made when due (first tested scenario)", "unpaid": "unpaid", "paid": "paid", "due": "due", "tested": "tested", "of": "of",
                "NOT_REPRODUCIBLE_PLAN_MISSING": "not reproducible here: the plan version it was saved on is not in this package", "NOT_REPRODUCIBLE_PLAN_MISMATCH": "not reproducible here: the carried plan version does not match the version it was saved on",
                "next_missing": "Next step: ask the sender for a new package of this project (a current export carries the earlier versions that saved runs and briefs use). Nothing was replaced by the current version.",
                "next_mismatch": "Next step: do not rely on this record; ask the sender for a fresh export. Nothing was replaced by another version.",
                "h": "Saved runs and briefs recomputed here (unreviewed)", "lead": "Each is recomputed from the exact plan version it was saved on (carried in the package); a reproduced computation says nothing about historical truth, source accuracy, untested combinations or acceptance."},
        "fr": {"SENSITIVITY": "passage de sensibilité borné", "SOURCE_REVISION": "révision de source", "FUNDING_BRIEF": "note de plan enregistrée", "FINANCING_TERMS": "modalités de financement enregistrées", "new_shares_at": "actions nouvelles à {p}", "not_determined": "non déterminé (jamais compté comme 0)", "potential": "maximum potentiel", "unbounded": "non borné", "plan": "version du plan", "CURRENT": "actuelle", "HISTORICAL": "version antérieure (transmise)",
                "first": "premier paiement non intégralement effectué à l’échéance", "covered": "chaque paiement listé effectué à l’échéance (premier scénario testé)", "unpaid": "impayé", "paid": "payé", "due": "dû", "tested": "testées", "of": "sur",
                "NOT_REPRODUCIBLE_PLAN_MISSING": "non reproductible ici : la version du plan utilisée n’est pas dans ce dossier", "NOT_REPRODUCIBLE_PLAN_MISMATCH": "non reproductible ici : la version transmise ne correspond pas à celle utilisée",
                "next_missing": "Étape suivante : demandez à l’expéditeur un nouveau dossier de ce projet (un export actuel transmet les versions antérieures utilisées par les passages et notes enregistrés). Rien n’a été remplacé par la version actuelle.",
                "next_mismatch": "Étape suivante : ne vous fiez pas à cet enregistrement ; demandez un nouvel export. Rien n’a été remplacé par une autre version.",
                "h": "Passages et notes enregistrés recalculés ici (non revus)", "lead": "Chacun est recalculé à partir de la version exacte du plan sur laquelle il a été enregistré (transmise dans le dossier) ; un calcul reproduit ne dit rien de la vérité historique, de l’exactitude des sources, des combinaisons non testées ni d’une acceptation."}}


def _why_fr(why: str) -> str:
    """R03-42 wi (R0342-WI-10): the typed reason a pinned plan version is not usable here, in French (the reason code stays as written)."""
    import re as _re
    if why == "the plan version this record was saved on is not in this package":
        return "la version du plan sur laquelle cet enregistrement a été enregistré n’est pas dans ce dossier"
    m = _re.fullmatch(r"the exporter could not carry it \((.+)\)", why)
    if m:                                                                     # IR42-207: the exporter's typed code in French too (the code stays visible)
        inner = {"NOT_IN_PRODUCER_STORE": "elle n’était pas dans l’espace de l’expéditeur", "NOT_A_PLAN_OF_THIS_PROJECT": "ce n’est pas un plan de ce projet", "NOT_CARRIED": "non transmise"}.get(m.group(1))
        return f"l’exportateur n’a pas pu la transmettre ({inner} — {m.group(1)})" if inner else f"l’exportateur n’a pas pu la transmettre (code {m.group(1)})"
    return {"the carried plan version does not match the version this brief was saved on": "la version du plan transmise ne correspond pas à celle sur laquelle cette note a été enregistrée",
            "the carried plan version does not match the version this run was saved on": "la version du plan transmise ne correspond pas à celle sur laquelle ce passage a été enregistré",
            "the carried plan version does not match the version these terms were saved on": "la version du plan transmise ne correspond pas à celle sur laquelle ces modalités ont été enregistrées",
            "the carried bytes of this version do not match its recorded hash": "les octets transmis de cette version ne correspondent pas à leur empreinte enregistrée"}.get(why, why)


def received_runs_html(lang, rows) -> str:
    """R03-28 W01 c: each saved run or brief with the plan version it was recomputed from and its dated result, or the typed reason and
    a next step when that version is not available here."""
    fr = lang == "fr"; w_ = lambda k: RUNW["fr" if fr else "en"].get(k, k); cl = "\u00a0:" if fr else ":"; items = []
    for x_ in rows:
        kind = x_.get("what") or x_["kind"]; st_ = x_["state"]
        txt = w_(st_) if st_.startswith("NOT_REPRODUCIBLE") else _vs(st_, lang)
        line = f'{e(x_.get("record") or "")} — {e(w_(kind))}{cl} <b data-d16-state="{e(st_)}">{e(txt)}</b>'
        if x_.get("plan"):
            line += f' · {e(w_("plan"))} <span data-d16-plan="{e(x_["plan"])}" data-d16-plan-version="{e(x_.get("plan_version") or "")}">{e(x_["plan"].replace("@", " v"))}</span>' + (f' ({e(w_(x_["plan_version"]))})' if x_.get("plan_version") else "")
        fu = x_.get("first_unpaid")
        if "first_unpaid" in x_:
            line += (f' · {e(w_("first"))}{cl} <span data-d16-first="{e(fu["id"])}@{e(fu.get("date") or "")}:{e(str(fu.get("unpaid")))}">{e(fu["id"])} {e(fu.get("date") or "")} — {e(w_("due"))} {e(K.num(str(fu.get("due")), lang))}, {e(w_("paid"))} {e(K.num(str(fu.get("paid")), lang))}, {e(w_("unpaid"))} {e(K.num(str(fu.get("unpaid")), lang))}</span>'
                     if fu else f' · <span data-d16-first="">{e(w_("covered"))}</span>')
        for dt_ in x_.get("dilution_totals") or []:                               # R03-49 wd (DC06e): a blocked total stays NOT DETERMINED
            nd_ = dt_["new_shares"] == "NOT_DETERMINED"
            line += f' · {e(w_("new_shares_at").format(p=K.num(str(dt_["price"]), lang)))}{(" (" + e(dt_["method"]) + ")") if dt_.get("method") else ""}{cl} <span data-d16-dilution="{e(str(dt_["new_shares"]))}">{e(w_("not_determined") if nd_ else K.num(str(dt_["new_shares"]), lang))}</span>'
        if "potential_total" in x_:
            line += f' · {e(w_("potential"))}{cl} <span data-d16-potential="{e(str(x_["potential_total"]))}">{e(w_("unbounded") if x_["potential_total"] == "UNBOUNDED" else K.num(str(x_["potential_total"]), lang))}</span>'
        if x_.get("tested") is not None and x_["kind"] == "SENSITIVITY":
            line += f' · {x_["tested"] - (x_.get("excluded") or 0)} {e(w_("tested"))} {e(w_("of"))} {e(str(x_.get("total")))}'
        if x_.get("disagreements"):                                                  # R03-42 wi (R0342-WI-08): what the revision record states vs the carried child
            dl = [f'{d_["key"]} → {d_["child"]}{(" " + d_["item"]) if d_.get("item") else ""}{chr(0xa0) + ":" if fr else ":"} ' + (f'l’enregistrement indique {d_["stated"]}, l’élément transmis contient {d_["carried"]}' if fr else f'the record states {d_["stated"]}, the carried child holds {d_["carried"]}') for d_ in x_["disagreements"][:6]]
            line += f'<br><span class="una" role="note" data-d16-disagrees="{e(str(len(x_["disagreements"])))}">{e((chr(0xa0) + "; ").join(dl) if fr else "; ".join(dl))}. {e(w_("next_mismatch"))}</span>'
        if st_ == "NOT_REPRODUCIBLE_PLAN_MISSING":
            line += f'<br><span class="una" role="note" data-d16-missing="{e(x_.get("missing") or "")}">{e(_why_fr(x_.get("why") or "") if fr else (x_.get("why") or ""))}. {e(w_("next_missing"))}</span>'
        elif st_ == "NOT_REPRODUCIBLE_PLAN_MISMATCH":
            line += f'<br><span class="una" role="note" data-d16-mismatch="{e(x_.get("plan") or "")}">{e(_why_fr(x_.get("why") or "") if fr else (x_.get("why") or ""))}. {e(w_("next_mismatch"))}</span>'
        items.append(f'<li data-d16-kind="{e(x_["kind"])}" data-d16-record="{e(x_.get("record") or "")}">{line}</li>')
    return f'<section data-received-runs="1"><h2>{e(w_("h"))}</h2><p>{e(w_("lead"))}</p><ul class=c>{"".join(items)}</ul></section>'


def received_searches_html(lang, ds) -> str:
    """R03-28 W02 d: a carried bounded-inverse draft, its domain (list or range), cap and selected value, rerun here."""
    fr = lang == "fr"; cl = " :" if fr else ":"; jl = lambda xs: (" ; " if fr else ", ").join(str(v) for v in xs or []); items = []
    for x_ in ds["rows"]:
        dm = x_.get("domain") or {}
        dom = (f'<span data-search-list="{e(";".join(str(v) for v in dm.get("values") or []))}">{"valeurs listées" if fr else "listed values"} [{e(jl(dm.get("values")))}]</span>' if dm.get("kind") == "LIST"
               else f'<span data-search-range="{e(str(dm.get("lower")))}:{e(str(dm.get("upper")))}">{"intervalle" if fr else "range"} [{e(str(dm.get("lower")))}, {e(str(dm.get("upper")))}], {"pas" if fr else "step"} {e(str(dm.get("step") or 1))}</span>')
        st_ = x_["state"]; txt = {"REPRODUCED": "reproduite (même valeur, même étendue évaluée)" if fr else "reproduced (same value, same evaluated scope)", "NOT_REPRODUCED": "NON reproduite" if fr else "NOT reproduced",
                                  "NOT_REPRODUCIBLE_SOURCE_PLAN_MISSING": "non reproductible ici\u00a0: la version source n’est pas dans ce dossier" if fr else "not reproducible here: the source plan version is not in this package", "REFUSED": "refusée" if fr else "refused"}.get(st_, st_)
        items.append(f'<li data-search-record="{e(x_["record"])}">{e(x_["record"])} ← {e(x_["from"].replace("@", " v"))}{cl} {dom}, {"plafond" if fr else "cap"} {e(str(x_.get("cap")))} — '
                     f'<span data-search-selected="{e(str(x_.get("selected")))}">{"valeur retenue" if fr else "selected value"} {e(str(x_.get("selected")))}</span> — <b data-search-state="{e(st_)}">{e(txt)}</b>'
                     + (f' · <span data-search-evaluated="{e(";".join(str(v) for v in x_.get("evaluated") or []))}">{"évaluées" if fr else "evaluated"} {e(jl(x_.get("evaluated")))}</span>' if x_.get("evaluated") is not None else "") + "</li>")
    h = "Recherches bornées recalculées ici (non revues)" if fr else "Bounded searches recomputed here (unreviewed)"
    lead = ("Chaque recherche est relancée avec le même moteur sur la version source transmise\u00a0; rien n’est affirmé pour les valeurs non listées ou non évaluées." if fr
            else "Each search is rerun with the same engine on the carried source version; nothing is claimed for values that were not listed or not evaluated.")
    return f'<section data-received-searches="{e(ds["state"])}"><h2>{e(h)}</h2><p>{e(lead)}</p><ul class=c>{"".join(items)}</ul></section>'


def received_etf_html(lang, d16, rows) -> str:
    """R03-26: what a recipient can check about the carried ETF drafts, recomputed from the records; author labels are assertions,
    a source counts as supplied only when its exact bytes are in the chosen folder, and nothing here is reviewed or accepted."""
    from decimal import Decimal as D_
    from v9.delta import etfcmp_view as EC
    fr = lang == "fr"; pc = lambda v: (K.num(str(D_(v) * 100), lang, 2) + (" %" if fr else "%")) if v not in (None, "") else "—"
    h = "Brouillons FNB recalculés ici (non revus)" if fr else "ETF drafts recomputed here (unreviewed)"
    note = ("Recalculés à partir des enregistrements transmis. Les hypothèses restent des hypothèses\u00a0; une source n’est « fournie » que si ses octets exacts sont dans le dossier choisi."
            if fr else "Recomputed from the carried records. Assumptions stay assumptions; a source counts as supplied only when its exact bytes are in the chosen folder.")
    items = []
    for x_ in rows:
        src = "; ".join(f'<code>{e(s_["sha256"][:12])}…</code> <span data-source-bytes="{e(s_["bytes"].split(" ")[0])}">{e(("fourni" if s_["bytes"] == "SUPPLIED" else "manquant (non fourni)") if fr else s_["bytes"].lower())}</span>' for s_ in x_.get("sources") or []) or "—"
        st = f'<b data-d16-state="{e(x_["state"])}">{e(_vs(x_["state"], lang))}</b>'
        if x_["kind"] == "ETF_RETURN_COMPARISON":
            fx = " · ".join(("contrôle fictif" if fr else "fictional control") for f_ in x_.get("fictional") or [] if f_)
            body = (f'{e(" / ".join(f_["ticker"] for f_ in x_["funds"]))}: <span data-d16-result="{e(x_["result"])}">{e(EC.wd(x_["result"], lang))}</span> — ' + ", ".join(f'{e(v_["fund"])} {e(v_["value"])}' for v_ in x_["values"])
                    + ("".join(f' · <span data-d16-reason="{e(c_)}">{e(EC.wd(c_, lang))}</span>' for c_ in x_["incompatible"] + x_["limited"])) + (f' · Δ {e(x_["difference_pp"])} pp' if x_.get("difference_pp") else "") + (f" · {e(fx)}" if fx else "")
                    + (f' · <span data-d16-hedging="{e((x_.get("hedging") or {}).get("state") or "NOT_RECORDED")}">{e(EC.HEDGE_SHORT["fr" if fr else "en"])}</span>')   # R03-43 xk (WF-06): every carried comparison
                    + "".join(f' · <span data-d16-later-rule="{e(l_["code"])}">{e(("règle ajoutée ensuite" if fr else "rule added later"))}{chr(0xa0) if fr else ""}: {e(EC.wd(l_["code"], lang))} ({e(l_["since"])})</span>' for l_ in x_.get("later_rules") or [])
                    + (f' · <span data-d16-stored="{e(x_["stored_result"])}">{e("résultat enregistré" if fr else "saved result")}{chr(0xa0) if fr else ""}: {e(EC.wd(x_["stored_result"], lang))}</span>' if x_.get("later_rules") and x_.get("stored_result") else ""))
        elif x_["kind"] == "COMPANY_LINK":
            body = (f'{e(x_.get("fund") or "")} — {e(x_.get("company") or "")}: <span data-d16-relationship="{e(x_.get("recipient_relationship") or "")}">{e(x_.get("recipient_relationship") or "")}</span>'
                    + (f' · {e(x_.get("holdings_as_of") or "")}' if x_.get("holdings_as_of") else "") + "".join(f' · <span data-d16-line="{e(l_["weight"])}">{pc(l_["weight"])}{(" · " + e(l_["shares"])) if l_.get("shares") else ""}</span>' for l_ in x_.get("lines") or [])
                    + "".join(f' · <span data-d16-ref="{e(r2["index_weight"])}">ref {pc(r2["index_weight"])}</span>' for r2 in x_.get("references") or [])
                    + (f' · <span data-d16-econ="UNKNOWN">{e("exposition par swap : inconnue (pas nulle)" if fr else "swap exposure: unknown (not zero)")}</span>' if x_.get("economic_exposure_through_swaps") else "")
                    + "".join(f' · <span data-d16-assumption="{e(a_)}">{e(a_)}</span>' for a_ in x_.get("assumptions") or []))
        else:
            cv = x_.get("coverage") or {}
            body = (f'{e(x_.get("fund") or "")} · {e(x_.get("as_of") or "")} · {e(x_.get("weight_basis") or "")} · <span data-d16-cov-attr="{e(cv.get("issuer_attributed") or "")}">{pc(cv.get("issuer_attributed"))}</span> / '
                    f'<span data-d16-cov-unknown="{e(cv.get("not_issuer_attributed") or "")}">{pc(cv.get("not_issuer_attributed"))}</span>' + (f' · <span data-d16-econ="UNKNOWN">{e("swap : inconnue" if fr else "swap: unknown")}</span>' if cv.get("swap_economic_exposure") else ""))
        items.append(f'<li data-d16-kind="{e(x_["kind"])}" data-d16-record="{e(x_["record"])}">{e(x_["record"])} — {st} — {body}<br><span class="mut">{e("Sources" if not fr else "Sources")}: {src}</span></li>')
    return f'<section data-received-etf="1"><h2>{e(h)}</h2><p><b data-d16-overall="{e(d16.get("state") or "")}">{e(_vs(d16.get("state"), lang))}</b></p><p class="mut">{e(note)}</p><ul class=c>{"".join(items)}</ul></section>'

# R03-43 xl: French typography (’ and U+00A0 before ; : ! ?) of this module's French display tables; keys, codes and stored records unchanged
from v9.delta import frtypo as _frtypo  # noqa: E402
_frtypo.fr_tables(X, KINDS, STATUS, REASONS, LINK, WORDS, FSTATE, RX, VSTATE, RUNW)
_frtypo.fr_values(REFUSALS_FR)
_frtypo.fr_values(MAP_FR)                                                  # R03-44 yj
