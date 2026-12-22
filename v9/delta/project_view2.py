"""Second half of the project pages (V10 R03-13): period bridges, payment calendar, boundary exploration, work plan, batch preview, conflicts, returned workbook, checkpoints, package, completeness, exports and templates; and the POST dispatcher for all project actions."""
from __future__ import annotations

import csv
import io
import json
import re

from v9.delta import isolation as _ISO                 # R03-48 wp: CSV text is parsed only by the protected reader
from v9.delta import batch as BA, bridges as BR, conflicts as CF, desk as K, frontier as F, observation as O, operations as OP, paycal as PC, pcheck as CK, ppackage as PP, practice, project_view as V, recon as RC, research as R, rproject as P, source_view as SV, srcindex as SI, tables as TB, thesis_view as TV, wb_return as WR, workbook_view as WV, workplan as WP, xlupdate as XU
from v9.delta.contracts import DeltaRefusal

e = K.esc; q1 = V.q1; hid = V.hid; a = V.a; fm = V.fm; num = V.num; tech = V.tech; L = V.L

X = {"en": {"b_title": "Period bridge", "b_lead": "Build a flow for a period the documents do not state directly. Dates are inclusive at both ends. A difference between two balances is shown as a balance change and cannot fill an operating-cash input.", "b_sub": "Subtract a shorter period from a longer one with the same start", "b_add": "Add two contiguous periods", "b_bal": "Compare a balance at two dates", "b_only_flows": "Subtract and add need two flows.", "b_only_bal": "Comparing balances needs two balances.", "b_pick": "Choose two observations from the shelf", "b_go": "Preview the bridge", "b_result": "Result", "b_equation": "Equation", "b_interval": "Interval", "b_refused": "This bridge is refused", "b_save": "Save bridge as a draft", "b_saved": "Saved bridges", "b_avail": "Available no earlier than", "b_after": "This result relies on a document available after the project's cutoff.", "b_unresolved": "Unresolved: a required input is missing or changed.", "b_recon": "Reconciliation draft that explains a basis difference (optional)", "b_note": "Draft note", "b_cannot": "Balance change, not a cash-flow figure. It cannot fill operating cash.", "input": "Input",
            "c_title": "Payment calendar", "c_new": "Start a calendar", "c_lbl": "Calendar name", "c_ccy": "Currency", "c_unit": "Unit", "c_open": "Opening usable cash", "c_create": "Create calendar", "c_none": "No calendar yet.", "c_result": "Result", "c_events": "Events in date order", "c_date": "Date", "c_event": "Event", "c_kind": "Kind", "c_amount": "Amount", "c_acct": "Account", "c_acct2": "Account or use", "c_status": "Basis", "c_bal": "Total cash after (all accounts, restricted included)", "c_short": "Shortfall", "c_first": "First payment that fails", "c_holds": "Every payment is met on these inputs.", "c_arith": "Arithmetic end of the window if every payment were made (not the feasibility answer)", "c_end": "Cash left if payments are made only as far as cash allows", "c_unknown": "Releases with no known date: not counted", "c_recur": "Recurrences expanded before use (assumptions unless the source gives the schedule)", "c_skipped": "Skipped: already a one-off with the same caption, date and amount", "c_orders": "Same-day order", "c_order_note": "No source fixes the order of same-day items, so both orders were tested.", "c_order_src": "Order stated by a source.", "c_payfirst": "Payments before receipts", "c_recfirst": "Receipts before payments", "c_edit": "Edit this calendar", "c_saverev": "Save as a new version", "c_savealt": "Save as an alternative", "c_addrow": "Add an event", "c_use": "Use", "c_receipt": "Receipt", "c_payment": "Payment", "c_transfer": "Transfer", "c_disclosed": "Disclosed", "c_assumed": "Assumed", "c_policy": "Policy assumption", "c_freq": "Repeats (optional)", "c_times": "How many times", "c_once": "Once", "c_monthly": "Monthly", "c_quarterly": "Quarterly", "c_source": "Source (optional)", "c_nosrc": "none", "c_from": "From account", "c_to": "To account", "c_unknownq": "If the date is unknown, say what is unknown", "c_label": "Caption", "c_versions": "Versions", "c_period_s": "Period start (optional)", "c_period_e": "Period end (optional)", "c_notes": "Saving a change creates a new draft. The earlier version and the sources stay as they were.", "c_perm": "Orders of same-day payments tested", "c_perm_note": "Tested orders only. The legal or contractual priority is not known from this.", "c_explore": "Explore boundaries on this calendar",
            "f_title": "Explore boundaries", "f_lead": "Try exact values of one or two inputs. Each tested point is kept and can be opened as a draft. Values between tested points are untested and remain unknown; counts are not probabilities.", "f_item": "Input", "f_field": "Field", "f_amount": "Amount", "f_date": "Date", "f_vals": "Values to test, comma-separated", "f_op": "Condition", "f_thr": "Threshold", "f_cap": "Maximum evaluations", "f_second": "Second input (optional)", "f_run": "Run and save", "f_results": "Tested points", "f_status": "Result", "f_slack": "Slack", "f_fail": "First failing payment", "f_end": "End balance", "f_openpt": "Open as draft", "f_summary": "Tested {n} of {t} points. Held at {h}. {u} not tested.", "f_interior": "Values between tested points are not known to hold.", "f_limit": "Search stopped at its limit: some points were not tested.", "f_unsupported": "Not explored", "f_change": "Outcome changes between", "f_nomono": "More than one change: no single safe range.", "f_stale": "The calendar changed after this was run. The results below are for its earlier version.", "f_saved": "Saved explorations", "f_needcal": "Save a calendar first.",
            "p_title": "Source questions", "p_lead": "What is missing, which document would answer it and what it could change. Consequences come from exact tests of the saved calendar, not from a score.", "p_field": "Unresolved field", "p_doc": "Document needed", "p_aff": "Could affect", "p_alt": "Alternatives, one per line: label | item | amount or date | value", "p_add": "Add source question", "p_eval": "Test the alternatives", "p_cons": "Consequence", "p_status": "Status", "p_park": "Park", "p_reopen": "Reopen", "p_note": "Note", "p_save": "Save", "p_link": "Link a local source (document pin)", "p_inter": "Interactions found", "p_inter_txt": "{a} and {b}: neither alone reverses the result ({x}, {y}); together they do ({z}).", "p_untested": "Some combinations were not tested, so interactions are not ruled out.", "p_export": "Download checklist", "p_none": "No source questions yet.", "p_purpose": "Purpose", "p_tested": "Tested: {n} of {t} combinations.", "p_avail": "Availability", "p_no_contact": "This list opens no website and contacts no one.", "p_needcal": "Save a calendar to test alternatives.",
            "cons": {"CHANGES_CONDITION": "Can change the condition's result", "CHANGES_FIRST_MISSED_PAYMENT": "Can change which payment fails first", "CHANGES_ONLY_TOGETHER": "Changes the result only together with another question", "CHANGES_ENDPOINT_ONLY": "Changes only the end balance; it cannot repair the earlier failure", "IRRELEVANT_WITHIN_TESTED": "No effect within the tested alternatives", "BLOCKED": "Blocked by a structural problem", "UNTESTED": "Not tested: no alternatives recorded"}, "purposes": {"CHANGES_CONDITION": "May change the condition", "TIGHTENS_DOCUMENTATION": "Only tightens documentation", "UNIT_OR_SCALE_ONLY": "Settles a unit or scale only", "POLICY_NOT_DECIDABLE": "Cannot decide a policy question"},
            "m_title": "Batch preview", "m_lead": "Up to ten draft changes, across this project's calendars. Each row stands on its own and none disappears. Only a compatible selection can be saved as a new draft checkpoint.", "m_target": "Calendar", "m_item": "Item", "m_field": "Field", "m_new": "New value", "m_src": "Source document", "m_add": "Add change", "m_rows": "Proposed changes", "m_out": "Check", "m_prev": "Preview selected", "m_comp": "Composition", "m_ok": "All selected rows are compatible.", "m_bad": "This selection cannot be saved: fix or deselect the flagged rows.", "m_old": "Old result", "m_new_r": "New result", "m_first": "First changed checkpoint", "m_unaffected": "Unaffected", "m_questions": "Questions and calendars", "m_save": "Save as a new draft checkpoint", "m_interrupt": "An earlier save did not finish. Nothing was published; you can save this same preview again.", "m_noneq": "Questions not linked to a calendar are not evaluated here.", "m_outcomes": {"NOT_SELECTED": "Not selected", "VALID": "Compatible", "DUPLICATE": "Duplicate of another row", "CONFLICTING": "Conflicts with another row", "MISSING_SOURCE": "Source not on file", "INCOMPATIBLE_PERIOD": "Different period", "INVALID_VALUE": "Not a valid value", "UNKNOWN_TARGET": "Unknown target", "NO_CHANGE": "Already this value", "MISSING_DEPENDENCY": "Depends on an unselected row"},
            "q_title": "Conflicts", "q_lead": "Observations are grouped only if they could be the same quantity. A different period or a stock against a flow is a difference, not an error. Copies of one document do not confirm each other.", "q_kind": "Kind", "q_a": "Observation A", "q_b": "Observation B", "q_origin": "Origin", "q_open": "Open side by side", "q_none": "Nothing to compare yet: add observations to the shelf.", "q_kinds": {"CONFLICT": "Conflict", "NON_COMPARABLE": "Not comparable", "MISSING_SCOPE": "Scope missing", "AMBIGUOUS_CONVENTION": "Ambiguous convention", "SUPERSEDED_REPRESENTATION": "A later version of the same document", "AGREE": "Agree"}, "q_ind": "Independent corroboration is not established.", "q_same": "Same origin: not independent.", "q_after": "Available after the project's cutoff: it cannot replace the earlier reading.", "q_expl": "Draft explanation", "q_exk": "Type", "q_ext": "Explanation", "q_exs": "Save explanation", "q_notes": "Saved explanations", "q_neither": "An explanation accepts neither value.", "q_ctx": "Table context", "q_edit": "Open in Compare sources", "q_exps": {"CONVENTION": "A convention", "RESTATEMENT": "A restatement", "TIMING_DIFFERENCE": "A timing difference", "UNRESOLVED_SOURCE": "Unresolved source"},
            "w_title": "Returned workbook", "w_lead": "Supported template workbooks only, not general Excel files. The file is read as data: nothing in it runs, and a cached formula value is never counted as a recalculation.", "w_export": "Export a workbook for this project", "w_q": "Question", "w_map": "Which calendar item does each cell correspond to? Leave empty if none.", "w_exp_btn": "Create workbook", "w_files": "Files in your workbook folder", "w_nofile": "No returned workbook in your folder. Put a copy there, then reload.", "w_exports": "Exports", "w_download": "Download", "w_inspect": "Inspect", "w_map_state": "Identity", "w_unmapped": "No export identity. Open the mapping page; nothing is guessed from names or values.", "w_mapped": "Linked to export", "w_diff": "Difference report", "w_vals": "Changed values", "w_other": "Findings", "w_blocking": "Refused for scenario use: ", "w_clean": "No blocking problems found.", "w_cell": "Cell", "w_was": "Was", "w_now": "Now", "w_choose": "Use these edits", "w_prev": "Preview scenario", "w_replaced": "Replaces", "w_manual": "These become manual assumptions; the source values stay on record.", "w_old": "Calendar before", "w_new": "Calendar after", "w_save": "Save as draft scenario", "w_recalc": "Not recalculated. Cached formula values are not used as a result.", "w_lineage": "Trace a result to its inputs", "w_ok_line": "Inputs reached", "w_bad_line": "Unsupported formula: this is not a verified lineage.", "w_unsupported": "Unsupported additions", "w_prepare": "Choose a question and a calendar, then map cells.", "w_template": "Template names", "w_recalc_btn": "Recalculate on this machine", "w_recalc_res": "Local recalculation",
            "k_title": "Checkpoints", "k_save": "Save a checkpoint", "k_note": "Note", "k_btn": "Save checkpoint", "k_list": "Saved checkpoints", "k_none": "None saved yet.", "k_open": "Open", "k_compare": "Compare two", "k_a": "First", "k_b": "Second", "k_cmp_btn": "Compare", "k_opened": "Checkpoint", "k_pinned": "Records pinned at this checkpoint", "k_unres": "Unresolved at this checkpoint", "k_fork": "Start a new draft from this checkpoint", "k_fork_n": "New project name", "k_fork_b": "Fork", "k_tbl": "What changed", "k_class": "Type of change", "k_where": "Where", "k_was": "Was", "k_now": "Now", "k_cons": "Consequence", "k_first": "First changed payment", "k_no_fin": "No financial change between these.", "k_pkg": "Reference package", "classes": {"SOURCE_IDENTITY_SAME_NUMBER": "Source version changed, number unchanged", "NUMERIC_INPUT": "Number changed", "CALENDAR_TIMING": "Date changed", "PERIOD_OR_BASIS": "Period or basis changed", "CONDITION_RESULT": "Result changed", "DRAFT_NOTE": "Draft note changed", "LANGUAGE_ONLY": "Label or translation only"},
            "g_title": "Reference package", "g_lead": "A zip that reopens and recomputes this project on another machine. It holds no source documents and no approvals. The recipient supplies matching files to check sources.", "g_dl": "Download package", "g_check": "Check", "g_arith": "Arithmetic replay", "g_src": "Source files", "g_repro": "Reproduced", "g_notrepro": "Not reproduced", "g_cov": "Attached: {a} of {n} required. Coverage: {c}.", "g_need": "Files a recipient must supply", "g_none": "None required.",
            "h_title": "Completeness", "h_lead": "What can be replayed now, what still needs a document, what conflicts, and what stays your decision. This is not an accuracy score.", "h_replay": "Can be replayed now", "h_need": "Needs a local document", "h_conf": "Conflicting representations", "h_owner": "Your decisions", "h_owner_txt": "No fact review, source adoption or workbook approval has been recorded by this project.", "h_cov": "{a} of {n} referenced records are present.", "h_omit": "Omitted or broken", "h_go": "Open",
            "x_title": "Event and derivation export", "x_lead": "A compact file for offline inspection. Machine-readable values are kept separate from display formatting; text is neutralized so a spreadsheet cannot treat it as a formula.", "x_csv": "Download CSV", "x_json": "Download JSON", "tpl": "Start from a template (optional)", "tpl_none": "No template", "tpl_make": "Save this project's structure as a template", "tpl_name": "Template name", "tpl_btn": "Save template", "tpl_note": "A template keeps structure and prompts only: no amounts, sources or decisions.", "search": "Search these documents", "search_btn": "Search", "search_note": "A hit is a place to look. It is not a checked number or an accepted fact.", "search_none": "No matches.", "search_q": "Phrase", "s_hits": "Found {n} time(s)", "s_missing": "Original not on file", "s_dup": "Same phrase appears several times; pick the occurrence on the source page.", "s_open": "Open at this passage"},
     "fr": {"b_title": "Pont entre périodes", "b_lead": "Construire un flux pour une période non indiquée directement par les documents. Les dates sont incluses aux deux bornes. Une différence entre deux soldes est présentée comme une variation de solde et ne peut pas alimenter une trésorerie d'exploitation.", "b_sub": "Soustraire une période courte d'une période longue de même début", "b_add": "Additionner deux périodes contiguës", "b_bal": "Comparer un solde à deux dates", "b_only_flows": "La soustraction et l'addition exigent deux flux.", "b_only_bal": "La comparaison exige deux soldes.", "b_pick": "Choisir deux observations", "b_go": "Prévisualiser le pont", "b_result": "Résultat", "b_equation": "Équation", "b_interval": "Intervalle", "b_refused": "Ce pont est refusé", "b_save": "Enregistrer le pont provisoire", "b_saved": "Ponts enregistrés", "b_avail": "Disponible au plus tôt le", "b_after": "Ce résultat repose sur un document disponible après la date limite du projet.", "b_unresolved": "Non résolu : une donnée requise est manquante ou modifiée.", "b_recon": "Brouillon expliquant une différence de base (facultatif)", "b_note": "Note provisoire", "b_cannot": "Variation de solde, pas un chiffre de flux de trésorerie. Elle ne peut pas alimenter la trésorerie d'exploitation.", "input": "Donnée",
            "c_title": "Calendrier de paiements", "c_new": "Démarrer un calendrier", "c_lbl": "Nom du calendrier", "c_ccy": "Devise", "c_unit": "Unité", "c_open": "Trésorerie utilisable d'ouverture", "c_create": "Créer le calendrier", "c_none": "Aucun calendrier.", "c_result": "Résultat", "c_events": "Événements par date", "c_date": "Date", "c_event": "Événement", "c_kind": "Type", "c_amount": "Montant", "c_acct": "Compte", "c_acct2": "Compte ou usage", "c_status": "Base", "c_bal": "Trésorerie totale après (tous les comptes, restreints compris)", "c_short": "Manque", "c_first": "Premier paiement non couvert", "c_holds": "Chaque paiement est couvert avec ces données.", "c_arith": "Fin de période arithmétique si chaque paiement était effectué (ce n'est pas la réponse de faisabilité)", "c_end": "Trésorerie restante si les paiements sont faits dans la limite du disponible", "c_unknown": "Libérations sans date connue : non comptées", "c_recur": "Récurrences développées avant usage (hypothèses sauf si la source donne le calendrier)", "c_skipped": "Ignoré : déjà un événement unique avec le même libellé, la même date et le même montant", "c_orders": "Ordre le même jour", "c_order_note": "Aucune source ne fixe l'ordre des opérations du même jour : les deux ordres ont été testés.", "c_order_src": "Ordre indiqué par une source.", "c_payfirst": "Paiements avant encaissements", "c_recfirst": "Encaissements avant paiements", "c_edit": "Modifier ce calendrier", "c_saverev": "Enregistrer une nouvelle version", "c_savealt": "Enregistrer comme variante", "c_addrow": "Ajouter un événement", "c_use": "Usage", "c_receipt": "Encaissement", "c_payment": "Paiement", "c_transfer": "Virement", "c_disclosed": "Publié", "c_assumed": "Hypothèse", "c_policy": "Hypothèse de politique", "c_freq": "Répétition (facultatif)", "c_times": "Nombre de fois", "c_once": "Une fois", "c_monthly": "Mensuel", "c_quarterly": "Trimestriel", "c_source": "Source (facultatif)", "c_nosrc": "aucune", "c_from": "Depuis le compte", "c_to": "Vers le compte", "c_unknownq": "Si la date est inconnue, dites ce qui est inconnu", "c_label": "Libellé", "c_versions": "Versions", "c_period_s": "Début de période (facultatif)", "c_period_e": "Fin de période (facultatif)", "c_notes": "Enregistrer une modification crée un nouveau brouillon. La version précédente et les sources restent telles quelles.", "c_perm": "Ordres testés des paiements du même jour", "c_perm_note": "Ordres testés uniquement. La priorité légale ou contractuelle n'est pas connue pour autant.", "c_explore": "Explorer les limites de ce calendrier",
            "f_title": "Explorer les limites", "f_lead": "Essayez des valeurs exactes d'une ou deux données. Chaque point testé est conservé et peut être ouvert comme brouillon. Les valeurs entre les points testés restent inconnues ; les décomptes ne sont pas des probabilités.", "f_item": "Donnée", "f_field": "Champ", "f_amount": "Montant", "f_date": "Date", "f_vals": "Valeurs à tester, séparées par des virgules", "f_op": "Condition", "f_thr": "Seuil", "f_cap": "Nombre maximal d'évaluations", "f_second": "Seconde donnée (facultatif)", "f_run": "Lancer et enregistrer", "f_results": "Points testés", "f_status": "Résultat", "f_slack": "Marge", "f_fail": "Premier paiement non couvert", "f_end": "Solde final", "f_openpt": "Ouvrir comme brouillon", "f_summary": "{n} points testés sur {t}. Respecté pour {h}. {u} non testés.", "f_interior": "Rien ne permet d'affirmer que les valeurs entre les points testés respectent la condition.", "f_limit": "Recherche arrêtée à sa limite : certains points n'ont pas été testés.", "f_unsupported": "Non explorés", "f_change": "Le résultat change entre", "f_nomono": "Plusieurs changements : pas de plage sûre unique.", "f_stale": "Le calendrier a changé après ce calcul. Les résultats ci-dessous concernent sa version antérieure.", "f_saved": "Explorations enregistrées", "f_needcal": "Enregistrez d'abord un calendrier.",
            "p_title": "Questions documentaires", "p_lead": "Ce qui manque, quel document y répondrait et ce que cela pourrait changer. Les conséquences viennent de tests exacts sur le calendrier enregistré, et non d'un score.", "p_field": "Champ non résolu", "p_doc": "Document nécessaire", "p_aff": "Pourrait affecter", "p_alt": "Variantes, une par ligne : libellé | élément | montant ou date | valeur", "p_add": "Ajouter la question", "p_eval": "Tester les variantes", "p_cons": "Conséquence", "p_status": "État", "p_park": "Mettre de côté", "p_reopen": "Rouvrir", "p_note": "Note", "p_save": "Enregistrer", "p_link": "Lier une source locale (identifiant du document)", "p_inter": "Interactions trouvées", "p_inter_txt": "{a} et {b} : aucune seule ne renverse le résultat ({x}, {y}) ; ensemble, oui ({z}).", "p_untested": "Certaines combinaisons n'ont pas été testées : des interactions ne sont pas exclues.", "p_export": "Télécharger la liste", "p_none": "Aucune question pour l'instant.", "p_purpose": "Objet", "p_tested": "Testé : {n} combinaisons sur {t}.", "p_avail": "Disponibilité", "p_no_contact": "Cette liste n'ouvre aucun site et ne contacte personne.", "p_needcal": "Enregistrez un calendrier pour tester des variantes.",
            "cons": {"CHANGES_CONDITION": "Peut changer le résultat de la condition", "CHANGES_FIRST_MISSED_PAYMENT": "Peut changer le premier paiement non couvert", "CHANGES_ONLY_TOGETHER": "Ne change le résultat qu'avec une autre question", "CHANGES_ENDPOINT_ONLY": "Ne change que le solde final ; ne peut réparer l'échec antérieur", "IRRELEVANT_WITHIN_TESTED": "Aucun effet dans les variantes testées", "BLOCKED": "Bloquée par un problème de structure", "UNTESTED": "Non testée : aucune variante enregistrée"}, "purposes": {"CHANGES_CONDITION": "Peut changer la condition", "TIGHTENS_DOCUMENTATION": "Renforce seulement la documentation", "UNIT_OR_SCALE_ONLY": "Règle seulement une unité ou une échelle", "POLICY_NOT_DECIDABLE": "Ne peut trancher une question de politique"},
            "m_title": "Aperçu par lot", "m_lead": "Jusqu'à dix modifications provisoires sur les calendriers de ce projet. Chaque ligne est examinée séparément et aucune ne disparaît. Seule une sélection compatible peut devenir un nouveau point de contrôle provisoire.", "m_target": "Calendrier", "m_item": "Élément", "m_field": "Champ", "m_new": "Nouvelle valeur", "m_src": "Document source", "m_add": "Ajouter la modification", "m_rows": "Modifications proposées", "m_out": "Vérification", "m_prev": "Prévisualiser la sélection", "m_comp": "Composition", "m_ok": "Toutes les lignes sélectionnées sont compatibles.", "m_bad": "Cette sélection ne peut être enregistrée : corrigez ou décochez les lignes signalées.", "m_old": "Ancien résultat", "m_new_r": "Nouveau résultat", "m_first": "Premier point modifié", "m_unaffected": "Non touchés", "m_questions": "Questions et calendriers", "m_save": "Enregistrer un nouveau point de contrôle provisoire", "m_interrupt": "Un enregistrement antérieur n'a pas abouti. Rien n'a été publié ; vous pouvez enregistrer de nouveau ce même aperçu.", "m_noneq": "Les questions non liées à un calendrier ne sont pas évaluées ici.", "m_outcomes": {"NOT_SELECTED": "Not selected", "VALID": "Compatible", "DUPLICATE": "Doublon d'une autre ligne", "CONFLICTING": "En conflit avec une autre ligne", "MISSING_SOURCE": "Source non conservée", "INCOMPATIBLE_PERIOD": "Période différente", "INVALID_VALUE": "Valeur non valide", "UNKNOWN_TARGET": "Cible inconnue", "NO_CHANGE": "Déjà cette valeur", "MISSING_DEPENDENCY": "Dépend d'une ligne non sélectionnée"},
            "q_title": "Conflits", "q_lead": "Les observations ne sont regroupées que si elles peuvent désigner la même quantité. Une autre période ou un stock face à un flux est une différence, pas une erreur. Des copies d'un même document ne se confirment pas.", "q_kind": "Type", "q_a": "Observation A", "q_b": "Observation B", "q_origin": "Origine", "q_open": "Ouvrir côte à côte", "q_none": "Rien à comparer : ajoutez des observations.", "q_kinds": {"CONFLICT": "Conflit", "NON_COMPARABLE": "Non comparable", "MISSING_SCOPE": "Portée manquante", "AMBIGUOUS_CONVENTION": "Convention ambiguë", "SUPERSEDED_REPRESENTATION": "Version ultérieure du même document", "AGREE": "Concordent"}, "q_ind": "La corroboration indépendante n'est pas établie.", "q_same": "Même origine : pas indépendant.", "q_after": "Disponible après la date limite du projet : ne peut remplacer la lecture antérieure.", "q_expl": "Explication provisoire", "q_exk": "Type", "q_ext": "Explication", "q_exs": "Enregistrer l'explication", "q_notes": "Explications enregistrées", "q_neither": "Une explication n'accepte aucune des deux valeurs.", "q_ctx": "Contexte du tableau", "q_edit": "Ouvrir dans Comparer les sources", "q_exps": {"CONVENTION": "Une convention", "RESTATEMENT": "Un retraitement", "TIMING_DIFFERENCE": "Un décalage temporel", "UNRESOLVED_SOURCE": "Source non résolue"},
            "w_title": "Classeur retourné", "w_lead": "Uniquement les classeurs du modèle pris en charge, pas tout fichier Excel. Le fichier est lu comme données : rien ne s'y exécute, et une valeur de formule en cache n'est jamais comptée comme un recalcul.", "w_export": "Exporter un classeur pour ce projet", "w_q": "Question", "w_map": "À quel élément du calendrier chaque cellule correspond-elle ? Laissez vide sinon.", "w_exp_btn": "Créer le classeur", "w_files": "Fichiers de votre dossier de classeurs", "w_nofile": "Aucun classeur retourné dans votre dossier. Déposez-y une copie, puis rechargez.", "w_exports": "Exports", "w_download": "Télécharger", "w_inspect": "Examiner", "w_map_state": "Identité", "w_unmapped": "Aucune identité d'export. Ouvrez la page de cartographie ; rien n'est déduit des noms ou des valeurs.", "w_mapped": "Lié à l'export", "w_diff": "Rapport des différences", "w_vals": "Valeurs modifiées", "w_other": "Constats", "w_blocking": "Refusé pour un scénario : ", "w_clean": "Aucun problème bloquant.", "w_cell": "Cellule", "w_was": "Avant", "w_now": "Après", "w_choose": "Utiliser ces modifications", "w_prev": "Prévisualiser le scénario", "w_replaced": "Remplace", "w_manual": "Ces valeurs deviennent des hypothèses manuelles ; les valeurs sources restent enregistrées.", "w_old": "Calendrier avant", "w_new": "Calendrier après", "w_save": "Enregistrer comme scénario provisoire", "w_recalc": "Non recalculé. Les valeurs de formule en cache ne sont pas utilisées comme résultat.", "w_lineage": "Remonter d'un résultat à ses données", "w_ok_line": "Données atteintes", "w_bad_line": "Formule non prise en charge : ce n'est pas un lignage vérifié.", "w_unsupported": "Ajouts non pris en charge", "w_prepare": "Choisissez une question et un calendrier, puis associez les cellules.", "w_template": "Noms du modèle", "w_recalc_btn": "Recalculer sur cette machine", "w_recalc_res": "Recalcul local",
            "k_title": "Points de contrôle", "k_save": "Enregistrer un point de contrôle", "k_note": "Note", "k_btn": "Enregistrer le point de contrôle", "k_list": "Points de contrôle enregistrés", "k_none": "Aucun.", "k_open": "Ouvrir", "k_compare": "Comparer deux points", "k_a": "Premier", "k_b": "Second", "k_cmp_btn": "Comparer", "k_opened": "Point de contrôle", "k_pinned": "Enregistrements figés à ce point", "k_unres": "Non résolu à ce point", "k_fork": "Démarrer un nouveau brouillon depuis ce point", "k_fork_n": "Nom du nouveau projet", "k_fork_b": "Dupliquer", "k_tbl": "Ce qui a changé", "k_class": "Type de changement", "k_where": "Où", "k_was": "Avant", "k_now": "Après", "k_cons": "Conséquence", "k_first": "Premier paiement modifié", "k_no_fin": "Aucun changement financier entre les deux.", "k_pkg": "Dossier de référence", "classes": {"SOURCE_IDENTITY_SAME_NUMBER": "Version de source modifiée, chiffre inchangé", "NUMERIC_INPUT": "Chiffre modifié", "CALENDAR_TIMING": "Date modifiée", "PERIOD_OR_BASIS": "Période ou base modifiée", "CONDITION_RESULT": "Résultat modifié", "DRAFT_NOTE": "Note provisoire modifiée", "LANGUAGE_ONLY": "Libellé ou traduction uniquement"},
            "g_title": "Dossier de référence", "g_lead": "Une archive qui rouvre et recalcule ce projet sur une autre machine. Elle ne contient ni documents sources ni approbations. Le destinataire fournit les fichiers correspondants pour vérifier les sources.", "g_dl": "Télécharger le dossier", "g_check": "Vérification", "g_arith": "Recalcul arithmétique", "g_src": "Fichiers sources", "g_repro": "Reproduit", "g_notrepro": "Non reproduit", "g_cov": "Joints : {a} sur {n} requis. Couverture : {c}.", "g_need": "Fichiers à fournir par le destinataire", "g_none": "Aucun requis.",
            "h_title": "État d'avancement", "h_lead": "Ce qui peut être rejoué maintenant, ce qui exige encore un document, ce qui est en conflit, et ce qui reste votre décision. Ce n'est pas une note d'exactitude.", "h_replay": "Rejouable maintenant", "h_need": "Exige un document local", "h_conf": "Représentations en conflit", "h_owner": "Vos décisions", "h_owner_txt": "Ce projet n'a enregistré aucune revue de fait, adoption de source ou approbation de classeur.", "h_cov": "{a} sur {n} enregistrements référencés sont présents.", "h_omit": "Omis ou rompus", "h_go": "Ouvrir",
            "x_title": "Export des événements et dérivations", "x_lead": "Un fichier compact pour consultation hors ligne. Les valeurs exploitables sont séparées de leur mise en forme ; le texte est neutralisé pour qu'un tableur ne le prenne pas pour une formule.", "x_csv": "Télécharger le CSV", "x_json": "Télécharger le JSON", "tpl": "Partir d'un modèle (facultatif)", "tpl_none": "Aucun modèle", "tpl_make": "Enregistrer la structure de ce projet comme modèle", "tpl_name": "Nom du modèle", "tpl_btn": "Enregistrer le modèle", "tpl_note": "Un modèle ne conserve que la structure et les invites : ni montants, ni sources, ni décisions.", "search": "Rechercher dans ces documents", "search_btn": "Rechercher", "search_note": "Un résultat indique où regarder. Ce n'est ni un chiffre vérifié, ni un fait accepté.", "search_none": "Aucun résultat.", "search_q": "Expression", "s_hits": "Trouvé {n} fois", "s_missing": "Original non conservé", "s_dup": "Cette expression apparaît plusieurs fois ; choisissez l'occurrence sur la page source.", "s_open": "Ouvrir à ce passage"}}


def x(k, lang):
    return X["fr" if lang == "fr" else "en"][k]


shell = V.shell


STATUS = {"en": {"HOLDS": "Holds", "FAILS": "Fails", "DEPENDS_ON_SAME_DAY_ORDER": "Depends on same-day order", "OPEN": "Open", "PARKED": "Parked", "LINKED": "Linked to a source", "DONE": "Done", "NONE_ATTACHED": "none attached", "INCOMPLETE": "incomplete", "COMPLETE": "complete", "NO_REQUIREMENTS": "nothing required", "MISMATCH": "a file does not match", "OK": "Available", "BROKEN": "Reference broken", "NOT_EVALUATED": "Not evaluated"},
          "fr": {"HOLDS": "Respecté", "FAILS": "Non respecté", "DEPENDS_ON_SAME_DAY_ORDER": "Dépend de l'ordre le même jour", "OPEN": "Ouverte", "PARKED": "Mise de côté", "LINKED": "Liée à une source", "DONE": "Terminée", "NONE_ATTACHED": "aucun joint", "INCOMPLETE": "incomplète", "COMPLETE": "complète", "NO_REQUIREMENTS": "rien de requis", "MISMATCH": "un fichier ne correspond pas", "OK": "Disponible", "BROKEN": "Référence rompue", "NOT_EVALUATED": "Non évalué"}}
FINDINGS = {"en": {"FORMULA_CHANGED": "A protected formula changed", "NAME_MISSING": "A required named cell is missing", "NAME_DUPLICATED": "A named cell is duplicated", "CELL_MOVED": "A named cell moved", "CURRENCY_OR_UNIT_CHANGED": "Currency, unit or entity changed", "PERIOD_CHANGED": "A column's dates changed", "HIDDEN_TARGET": "A mapped cell is hidden", "MERGED_TARGET": "A mapped cell is merged", "SCALED_DISPLAY": "A mapped cell shows a scaled value", "NOT_A_NUMBER": "A value is not a number", "NON_FINITE": "A value is not finite", "FORMULA_IN_INPUT": "An input holds a formula",
                   "PROTECTED_CHANGED": "A protected cell changed", "CELL_ADDED": "A value or formula was added outside the inputs", "CELL_MISSING": "A protected cell is missing", "FORMAT_CHANGED": "A display format changed",
                   "LAYOUT_CHANGED": "Hidden rows or columns, merged cells or other layout changed", "NAMES_CHANGED": "The named cells changed", "NAME_SHADOWED": "A sheet-level name hides a workbook name", "STRUCTURE_CHANGED": "The sheets changed",
                   "DATE_SYSTEM": "The 1904 date system was switched on", "AMBIGUOUS": "A cell or row has no unambiguous address", "FORBIDDEN": "Refused content", "REEXPORT_REQUIRED": "This export cannot be checked; export the workbook again"},
            "fr": {"FORMULA_CHANGED": "Une formule protégée a changé", "NAME_MISSING": "Une cellule nommée requise manque", "NAME_DUPLICATED": "Une cellule nommée est en double", "CELL_MOVED": "Une cellule nommée a été déplacée", "CURRENCY_OR_UNIT_CHANGED": "La devise, l'unité ou l'entité a changé", "PERIOD_CHANGED": "Les dates d'une colonne ont changé", "HIDDEN_TARGET": "Une cellule associée est masquée", "MERGED_TARGET": "Une cellule associée est fusionnée", "SCALED_DISPLAY": "Une cellule associée affiche une valeur mise à l'échelle", "NOT_A_NUMBER": "Une valeur n'est pas un nombre", "NON_FINITE": "Une valeur n'est pas finie", "FORMULA_IN_INPUT": "Une donnée contient une formule",
                   "PROTECTED_CHANGED": "Une cellule protégée a changé", "CELL_ADDED": "Une valeur ou une formule a été ajoutée hors des données", "CELL_MISSING": "Une cellule protégée manque", "FORMAT_CHANGED": "Un format d'affichage a changé",
                   "LAYOUT_CHANGED": "Lignes ou colonnes masquées, cellules fusionnées ou autre mise en page modifiées", "NAMES_CHANGED": "Les cellules nommées ont changé", "NAME_SHADOWED": "Un nom de feuille masque un nom du classeur", "STRUCTURE_CHANGED": "Les feuilles ont changé",
                   "DATE_SYSTEM": "Le système de dates 1904 a été activé", "AMBIGUOUS": "Une cellule ou une ligne n'a pas d'adresse non ambiguë", "FORBIDDEN": "Contenu refusé", "REEXPORT_REQUIRED": "Cet export ne peut pas être vérifié ; exportez de nouveau le classeur"}}
BRIDGE_WHY = {"en": {"BALANCE_NOT_FLOW": "These are balances, and subtracting balances does not give an operating flow. Choose Compare a balance at two dates.", "NOT_TWO_BALANCES": "Comparing balances needs two balances at stated dates.", "SAME_DATE": "Both balances are at the same date.", "OPERAND_HAS_NO_VALUE": "An input has no stated value, for example a dash.", "SCOPE_NOT_ESTABLISHED": "A required field is unknown: {missing}. Add it from the document.", "REALIZED_AND_FORECAST_MIXED": "A realized figure cannot be combined with a forecast.", "ENTITY_DIFFERS": "The two inputs are for different entities.", "METRIC_DIFFERS": "The two inputs are different measures.", "CURRENCY_DIFFERS": "The two inputs are in different currencies.", "UNIT_DIFFERS": "The two inputs have different units.", "BASIS_DIFFERS_NEEDS_SOURCE_BACKED_RECONCILIATION": "The two inputs are on different accounting bases. Save a reconciliation that documents the difference first.", "INTERVAL_NOT_ESTABLISHED": "The dates of an input are not established.", "NOT_NESTED_FROM_SAME_START": "The periods do not start on the same date: {longer_start} and {shorter_start}.", "NOT_NESTED": "One period does not contain the other: {longer_end} and {shorter_end}.", "INTERVALS_OVERLAP": "The periods overlap: the first ends {first_end}, the second starts {second_start}.", "INTERVALS_LEAVE_A_GAP": "The periods leave a gap: the first ends {first_end}, the second starts {second_start}.", "INPUT_MISSING": "A required input can no longer be read.", "UNSUPPORTED_OPERATION": "This calculation is not offered.", "UNKNOWN_OPERATION": "Unknown operation."},
              "fr": {"BALANCE_NOT_FLOW": "Ce sont des soldes, et les soustraire ne donne pas un flux d'exploitation. Choisissez Comparer un solde à deux dates.", "NOT_TWO_BALANCES": "La comparaison exige deux soldes à des dates indiquées.", "SAME_DATE": "Les deux soldes sont à la même date.", "OPERAND_HAS_NO_VALUE": "Une donnée n'a pas de valeur indiquée, par exemple un tiret.", "SCOPE_NOT_ESTABLISHED": "Un champ requis est inconnu : {missing}. Ajoutez-le à partir du document.", "REALIZED_AND_FORECAST_MIXED": "Un chiffre réalisé ne peut être combiné à une prévision.", "ENTITY_DIFFERS": "Les deux données concernent des entités différentes.", "METRIC_DIFFERS": "Les deux données sont des mesures différentes.", "CURRENCY_DIFFERS": "Les deux données sont dans des devises différentes.", "UNIT_DIFFERS": "Les deux données ont des unités différentes.", "BASIS_DIFFERS_NEEDS_SOURCE_BACKED_RECONCILIATION": "Les deux données reposent sur des bases comptables différentes. Enregistrez d'abord un rapprochement qui documente l'écart.", "INTERVAL_NOT_ESTABLISHED": "Les dates d'une donnée ne sont pas établies.", "NOT_NESTED_FROM_SAME_START": "Les périodes ne commencent pas à la même date : {longer_start} et {shorter_start}.", "NOT_NESTED": "Une période ne contient pas l'autre : {longer_end} et {shorter_end}.", "INTERVALS_OVERLAP": "Les périodes se chevauchent : la première finit le {first_end}, la seconde commence le {second_start}.", "INTERVALS_LEAVE_A_GAP": "Les périodes laissent un écart : la première finit le {first_end}, la seconde commence le {second_start}.", "INPUT_MISSING": "Une donnée requise ne peut plus être lue.", "UNSUPPORTED_OPERATION": "Ce calcul n'est pas proposé.", "UNKNOWN_OPERATION": "Opération inconnue."}}
ROW_WHY_FR = {"DUPLICATE": "Même modification qu'une autre ligne.", "CONFLICTING": "D'autres lignes sélectionnées donnent à cet élément une valeur différente.", "MISSING_SOURCE": "Le document source n'est pas conservé ; rien n'appuie encore cette modification.", "INCOMPATIBLE_PERIOD": "La proposition couvre une autre période que cet élément.", "INVALID_VALUE": "Cette valeur n'est pas un montant valide.", "UNKNOWN_TARGET": "Cet élément n'appartient pas à ce projet.", "NO_CHANGE": "C'est déjà la valeur du calendrier.", "MISSING_DEPENDENCY": "Elle dépend d'une ligne non sélectionnée.", "NOT_SELECTED": "Ne fait pas partie de cette sélection."}


def st_(k, lang):
    return STATUS["fr" if lang == "fr" else "en"].get(k, k)


def find_(k, lang):
    return FINDINGS["fr" if lang == "fr" else "en"].get(k, k)


def _rec(desk, q):
    return V._pid(desk, q)


def template_options(desk, lang):
    ts = R.ResearchStore(desk.root).current("TEMPLATE")
    if not ts:
        return ""
    return f'<label>{e(x("tpl", lang))}<select name="template"><option value="">{e(x("tpl_none", lang))}</option>' + "".join(f'<option value="{K.esc_exact(t["id"])}">{e(t["name"])}</option>' for t in ts) + "</select></label>"


# ---------------------------------------------------------------- bridge
def _schedules(desk, rec):
    st = R.ResearchStore(desk.root); out = []
    for m in rec["body"]["members"]:
        if m["kind"] == "SCHEDULE":
            try:
                out.append(st.get(m["id"], m.get("rev")))
            except DeltaRefusal:
                pass
    return out


def v_bridge(desk, lang, q, csrf, flash=None):
    rec = _rec(desk, q); pid = rec["id"]; sel = V._sel(q); q = dict(q, sel=[sel]) if sel else q; out = [f'<p>{e(x("b_lead", lang))}</p>']
    if q1(q, "rec"):
        r = R.ResearchStore(desk.root).get(q1(q, "rec")); ro = BR.reopen(desk, r); out.append(_bridge_result(lang, r["body"]["result"], r["body"]["inputs"], ro["availability"], None))
        if ro["state"].startswith("UNRESOLVED"):
            out.append(f'<p class="una" role="alert">{e(x("b_unresolved", lang))} ({e(ro["state"])})</p>')
        if r["body"].get("note"):
            out.append(f'<p>{e(r["body"]["note"])}</p>')
        out.append(_to_question(lang, r, ro["state"]))
        out.append(V._back(lang, pid)); return shell(lang, x("b_title", lang), "".join(out), q, flash=flash)
    rows = [r for r in P.shelf_rows(desk, rec) if r["state"] == "OK"]; opts = "".join(f'<label><input type="checkbox" name="sel" value="{K.esc_exact(r["oid"])}"{" checked" if r["oid"] in sel.split(",") else ""}> {e(r["shelf"]["label"] or r.get("label"))} · {e(r["observation"]["raw"])} · {e(V._period(r["observation"]["period"], lang))} · {e({"FLOW": x("c_kind", lang) and "flux" if lang == "fr" else "flow", "BALANCE": "solde" if lang == "fr" else "balance"}.get(r["observation"]["measure"], "?"))}</label>' for r in rows)
    op = q1(q, "op") or "SUBTRACT_NESTED"; ops = "".join(f'<option value="{K.esc_exact(k)}"{" selected" if k == op else ""}>{e(x({"SUBTRACT_NESTED": "b_sub", "ADD_CONTIGUOUS": "b_add", "BALANCE_CHANGE": "b_bal"}[k], lang))}</option>' for k in BR.OPS)
    recons = [r for r in R.ResearchStore(desk.root).current("RECONCILIATION") if r["body"]["project"] == pid]; rec_opts = "<option value=''></option>" + "".join(f'<option value="{K.esc_exact(r["id"])}"{" selected" if r["id"] == q1(q, "rd") else ""}>{e(r["id"])}</option>' for r in recons)
    out.append(fm("/project/bridge", lang, hid("pid", pid) + f'<fieldset><legend>{e(x("b_pick", lang))}</legend>{opts or e(V.x("no_shelf", lang))}</fieldset><label>{e(V.x("op", lang))}<select name="op">{ops}</select></label><label>{e(x("b_recon", lang))}<select name="rd">{rec_opts}</select></label>', csrf, button=x("b_go", lang), method="get"))
    selected = [s_ for s_ in sel.split(",") if s_]
    if len(selected) == 2:
        p = BR.preview(desk, rec, selected, op, recon_id=q1(q, "rd") or None); out.append(_bridge_result(lang, p["result"], p["rows"], p["availability"], p))
        if p["result"]["state"] in ("DERIVED", "BALANCE_COMPARISON"):
            out.append(fm("/project/bridge/save", lang, hid("pid", pid) + hid("sel", sel) + hid("op", op) + hid("rd", q1(q, "rd")) + hid("preview_id", p["preview_id"]) + f'<label>{e(x("b_note", lang))}<input name="note" style="width:100%"></label>', csrf, button=x("b_save", lang)) + f'<p><a href="{e(L("/project/bridge", lang, pid=pid))}">{e(V.x("cancel", lang))}</a></p>')
    saved = [r for r in R.ResearchStore(desk.root).current("BRIDGE") if r["body"]["project"] == pid]
    if saved:
        out.append(f'<section><h2>{e(x("b_saved", lang))}</h2><ul class=c>' + "".join(f'<li>{a("/project/bridge", lang, r["name"], pid=pid, rec=r["id"])} = {e(num(r["body"]["result"]["result"]["value"], lang))} <small>({e(r["id"])}@{e(str(r["revision"]))})</small></li>' for r in saved) + "</ul></section>")
    out.append(V._back(lang, pid))
    return shell(lang, x("b_title", lang), "".join(out), q, flash=flash)


TOQ = {"en": ("Use this derived flow in a payment question", "Opens the question form with this bridge named as the amount of receipt R1 (as an ASSUMED future receipt). Nothing is saved: you choose the company, case, payment, date and note, preview it, and save it there. The amount is recomputed from both source cells when you preview and save.",
              "Only a 'subtract a nested period' result can feed a question amount.", "This bridge's source cells do not read as pinned now; it cannot feed a question until it is redone."),
       "fr": ("Utiliser ce flux dérivé dans une question de paiement", "Ouvre le formulaire de question avec ce pont comme montant de l'encaissement R1 (encaissement futur SUPPOSÉ). Rien n'est enregistré : vous choisissez la société, le dossier, le paiement, la date et la note, vous prévisualisez et vous enregistrez là-bas. Le montant est recalculé à partir des deux cellules sources à l'aperçu et à l'enregistrement.",
              "Seul un résultat « soustraire une période incluse » peut alimenter un montant de question.", "Les cellules sources de ce pont ne se lisent plus comme épinglées ; il ne peut alimenter une question qu'une fois refait.")}


def _to_question(lang, r, state) -> str:
    """R03-30 W02 a: a navigation link carrying identifiers only (bridge id@revision, entity) to the question form; it saves nothing."""
    t_ = TOQ["fr" if lang == "fr" else "en"]; b = r["body"]
    if b.get("op") != "SUBTRACT_NESTED" or (b.get("result") or {}).get("state") != "DERIVED":
        return f'<p class="mut" data-to-question="NOT_ELIGIBLE">{e(t_[2])}</p>'
    if state != "RECOMPUTED_SAME":
        return f'<p class="una" data-to-question="{e(state)}">{e(t_[3])}</p>'
    ent = (b["result"].get("result") or {}).get("entity") or ""
    href = K.href("/question", lang, {"company": ent, "tpl": "OBLIGATION", "rc_on": "1", "rc_1_origin": "DERIVED", "rc_1_ref": f'{r["id"]}@{r["revision"]}', "rc_1_occ": "ASSUMED"})
    return f'<p data-to-question="{e(r["id"])}@{e(str(r["revision"]))}"><a href="{e(href)}">{e(t_[0])}</a><br><small>{e(t_[1])}</small></p>'


def _bridge_result(lang, res, rows, av, p):
    if res.get("state") in ("REFUSED", "UNRESOLVED"):
        fields = {k: (", ".join(map(str, v)) if isinstance(v, list) else v) for k, v in res.items()}
        tmpl = BRIDGE_WHY["fr" if lang == "fr" else "en"].get(res.get("reason"), res.get("reason") or "")
        try:
            msg = tmpl.format(**fields)
        except (KeyError, IndexError):
            msg = tmpl
        return f'<section><h2>{e(x("b_refused", lang))}</h2><p class="una" role="alert">{e(msg)}</p>' + tech(lang, f'<p class="mut">{e(res.get("reason"))}</p>') + "</section>"
    r = res["result"]; ins = "".join(f'<li>{e(x("input", lang))}{_frtypo.colon(lang)} {e(i.get("observation", i).get("raw"))} · {e(V._period(i.get("observation", i).get("period"), lang))} · {SV.open_html(lang, V.x("doc", lang), i.get("url"), None, sha=(i.get("observation") or {}).get("source", {}).get("doc_sha256"))}</li>' for i in rows)     # R03-50 wf (C)
    body = f'<section><h2>{e(x("b_result", lang))}</h2><p><b>{e(num(r["value"], lang))}</b> × {e(num(r["scale"], lang))} {e(r.get("currency"))}. {e(x("b_interval", lang))}{_frtypo.colon(lang)} {e(V._period(r["period"], lang) if r["period"].get("type") != "CHANGE_BETWEEN" else (r["period"]["start"] + " → " + r["period"]["end"]))}. {V.badge(lang)}</p><p>{e(x("b_equation", lang))}{_frtypo.colon(lang)} {e(res["equation"])}</p><ul class=c>{ins}</ul><p class="mut">{e(x("b_avail", lang))}{_frtypo.colon(lang)} {e((av or {}).get("date") or V.x("not_stated", lang))}.</p>'
    if res["state"] == "BALANCE_COMPARISON":
        body += f'<p class="banner">{e(x("b_cannot", lang))}</p>'
    if p and p.get("after_cutoff"):
        body += f'<p class="una">{e(x("b_after", lang))}</p>'
    return body + "</section>"


# ---------------------------------------------------------------- calendar
_KIND = lambda k, lang: x({"receipt": "c_receipt", "payment": "c_payment", "transfer": "c_transfer"}[k], lang)
_STAT = lambda s_, lang: x({"DISCLOSED": "c_disclosed", "ASSUMED": "c_assumed", "POLICY": "c_policy"}[s_], lang)


def _calendar_rec(desk, q, rec):
    sc = q1(q, "sc")
    if sc:
        return R.ResearchStore(desk.root).get(sc, int(q1(q, "rev")) if q1(q, "rev").isdecimal() else None)
    s_ = _schedules(desk, rec)
    return s_[-1] if s_ else None


def v_calendar(desk, lang, q, csrf, flash=None):
    rec = _rec(desk, q); pid = rec["id"]; c = _calendar_rec(desk, q, rec); out = []
    if c is None:
        out.append(f'<p>{e(x("c_none", lang))}</p>' + _new_calendar(lang, pid, csrf, q)); out.append(V._back(lang, pid)); return shell(lang, x("c_title", lang), "".join(out), q, flash=flash)
    cal = V.PC_cal(c); head = c["name"]
    out.append(_calendar_contract_html(cal, lang, pid, c, csrf, R.ResearchStore(desk.root).history(c["id"])[-1]["revision"]))                      # R03-34 W03: the calendar's calculation contract (and the migration preview)
    try:
        run = PC.run(cal)
    except DeltaRefusal as exc:
        if exc.code != "CALC_PRECISION":
            raise
        out.append(f'<p class="flash" role="alert" data-calendar-refused="CALC_PRECISION">{e(V.refusal(exc, lang) if hasattr(V, "refusal") else str(exc))}</p>'); out.append(V._back(lang, pid))
        return shell(lang, x("c_title", lang), "".join(out), q, flash=flash)
    w_ = run["worst"]; ff = w_["first_failure"]
    unconv = [a_["account"] for a_ in (run.get("account_currency_not_converted") or {}).get("accounts") or []]
    if unconv:                                                                     # R03-48 wf (XF1-PAYCAL-ACCT-CCY-01): an opening in another currency is counted
        head_ = (f'<b data-calendar-headline="NOT_DECIDED_ACCOUNT_CURRENCY">{e(ACCT_CCY_T[0 if lang != "fr" else 1].format(a=", ".join(unconv)))}</b> '   # 1:1, so neither 'every payment
                 + (f'{e(ACCT_CCY_T[2 if lang != "fr" else 3])}{_frtypo.colon(lang)} {e(ff["label"] or ff["id"])}, {e(ff["date"])}, {e(num(ff.get("shortfall"), lang))}' if ff else e(ACCT_CCY_T[4 if lang != "fr" else 5])))   # is met' nor a first failure is an answer
    else:
        head_ = (f'<b>{e(x("c_first", lang))}{_frtypo.colon(lang)}</b> {e(ff["label"] or ff["id"])}, {e(ff["date"])}. {e(x("c_short", lang))}{_frtypo.colon(lang)} <b>{e(num(ff.get("shortfall"), lang))}</b>' if ff else f'<b>{e(x("c_holds", lang))}</b>')
    res = f'<section><h2>{e(x("c_result", lang))}</h2><p>' + head_ + f'</p><p>{e(x("c_arith", lang))}{_frtypo.colon(lang)} <b>{e(num(w_["aggregate_end"], lang))}</b>. {e(x("c_end", lang))}{_frtypo.colon(lang)} {e(num(w_["end_total"], lang))}.</p>'
    if run["status"] == "DEPENDS_ON_SAME_DAY_ORDER":
        res += f'<p class="una">{e(x("c_order_note", lang))}</p>'
    res += _first_unmet_html(cal, run, lang)                                       # R03-45 zd (order §12): why the first payment is not met, and how the cash got there
    res += _cash_kind_html(cal, run, lang)                                         # R03-44 yc (order §08): the kind of this answer (derived)
    res += "</section>"; out.append(res)
    rows = []; acct = {a_["key"]: a_ for a_ in cal["accounts"]}
    item = {i["id"]: i for i in cal["items"]}
    for r_ in run["result"]["base"]["rows"]:
        base = item.get(str(r_["id"]).split("#")[0]) or {}
        rows.append([e(r_["date"]), e(r_.get("label") or r_["id"]), e(_KIND(r_["kind"], lang)), e(num(r_["amount"], lang)), e(r_.get("use") or base.get("account") or base.get("from") or ""), e(_STAT(base.get("status", "ASSUMED"), lang)) + (' <span class="tag">' + e("source") + "</span>" if base.get("source") else ""), e(num(r_["total_cash_after"], lang)), e(num(r_.get("shortfall"), lang) if r_.get("shortfall") else "")])
    out.append(f'<section><h2>{e(x("c_events", lang))}</h2>' + K.table(x("c_events", lang), [x("c_date", lang), x("c_event", lang), x("c_kind", lang), x("c_amount", lang), x("c_acct2", lang), x("c_status", lang), x("c_bal", lang), x("c_short", lang)], rows, numeric_from=3) + "</section>")
    ex = run["expansion"]; rec_ = [ev for ev in ex["events"] if ev.get("instance_of")]
    if rec_:
        out.append(f'<section><h2>{e(x("c_recur", lang))}</h2><ul class=c>' + "".join(f'<li>{e(ev["date"])} · {e(ev.get("label"))} · {e(num(ev["amount"], lang))}</li>' for ev in rec_) + "</ul>" + ("".join(f'<p class="mut">{e(x("c_skipped", lang))}{_frtypo.colon(lang)} {e(s_["id"])} ({e(s_["date"])})</p>' for s_ in ex["skipped"])) + "</section>")
    if ex["unknown_not_simulated"] or run["unknown_releases_in_run"]:
        out.append(f'<section><h2>{e(x("c_unknown", lang))}</h2><ul class=c>' + "".join(f'<li>{e(u["label"] or u["id"])}: {e(num(u["amount"], lang))}. {e(u["prerequisite"])}</li>' for u in ex["unknown_not_simulated"]) + "".join(f'<li>{e(u["id"])}: {e(u["prerequisite"])} ({e(u["assumed_date"])})</li>' for u in run["unknown_releases_in_run"]) + "</ul></section>")
    ord_rows = [[e({"PAYMENTS_FIRST": x("c_payfirst", lang), "RECEIPTS_FIRST": x("c_recfirst", lang)}[o]), e(ACCT_CCY_T[0 if lang != "fr" else 1].format(a=", ".join(unconv)) if unconv else x("c_holds", lang) if v_["holds"] else (x("c_first", lang) + " " + (v_["first_failure"] or {}).get("date", "")))] for o, v_ in run["by_order"].items()]
    out.append(f'<section><h2>{e(x("c_orders", lang))}</h2><p class="mut">{e(x("c_order_src" if run["same_day_declared_by_source"] else "c_order_note", lang))}</p>' + K.table(x("c_orders", lang), [x("c_orders", lang), x("c_result", lang)], ord_rows, numeric_from=9))
    perm = PC.same_day_permutations(cal)
    if perm["days"]:
        out.append(f'<p class="mut">{e(x("c_perm", lang))}{_frtypo.colon(lang)} {e(perm["evaluated"])} / {e(perm["permutations_total"])}. {e(x("c_perm_note", lang))}</p><ul class=c>' + "".join(f'<li>{e(json.dumps(r_["sequence"], ensure_ascii=False))}: {e(st_(r_["status"], lang))} {e((r_["first_unmet"] or {}).get("id") or "")}</li>' for r_ in perm["rows"]) + "</ul>")
    out.append("</section>")
    edit = "".join(f'<tr><th scope="row">{e(i.get("label") or i["id"])}</th><td><input name="d_{e(i["id"])}" value="{K.esc_exact(i.get("date") or "")}" aria-label="{e(x("c_date", lang))}"></td><td><input name="a_{e(i["id"])}" value="{K.esc_exact(i.get("amount"))}" aria-label="{e(x("c_amount", lang))}"></td><td><select name="s_{e(i["id"])}" aria-label="{e(x("c_status", lang))}">' + "".join(f'<option value="{K.esc_exact(k)}"{" selected" if i.get("status") == k else ""}>{e(_STAT(k, lang))}</option>' for k in PC.STATUSES) + "</select></td></tr>" for i in cal["items"])
    bridges = [r for r in R.ResearchStore(desk.root).current("BRIDGE") if r["body"]["project"] == pid]; src_opts = f'<option value="">{e(x("c_nosrc", lang))}</option>' + "".join(f'<option value="bridge:{e(r["id"])}">{e(r["name"])}</option>' for r in bridges) + "".join(f'<option value="oid:{e(s_["oid"])}">{e(s_["label"])}</option>' for s_ in rec["body"]["shelf"])
    accts = "".join(f'<option value="{K.esc_exact(k)}">{e(a_.get("label") or k)}</option>' for k, a_ in acct.items())
    addr = (f'<fieldset><legend>{e(x("c_addrow", lang))}</legend><div class="grid"><label>{e(x("c_kind", lang))}<select name="new_kind"><option value="">—</option><option value="payment">{e(x("c_payment", lang))}</option><option value="receipt">{e(x("c_receipt", lang))}</option><option value="transfer">{e(x("c_transfer", lang))}</option></select></label><label>{e(x("c_date", lang))}<input name="new_date"></label><label>{e(x("c_amount", lang))}<input name="new_amount"></label><label>{e(x("c_label", lang))}<input name="new_label"></label><label>{e(x("c_status", lang))}<select name="new_status">' + "".join(f'<option value="{k}">{e(_STAT(k, lang))}</option>' for k in PC.STATUSES) + f'</select></label><label>{e(x("c_acct", lang))}<select name="new_account">{accts}</select></label><label>{e(x("c_from", lang))}<select name="new_from"><option value=""></option>{accts}</select></label><label>{e(x("c_to", lang))}<select name="new_to"><option value=""></option>{accts}</select></label><label>{e(x("c_use", lang))}<input name="new_use"></label><label>{e(x("c_ccy", lang))}<input name="new_currency"></label><label>{e(x("c_freq", lang))}<select name="new_freq"><option value="">{e(x("c_once", lang))}</option><option value="monthly">{e(x("c_monthly", lang))}</option><option value="quarterly">{e(x("c_quarterly", lang))}</option></select></label><label>{e(x("c_times", lang))}<input name="new_count"></label><label>{e(x("c_source", lang))}<select name="new_source">{src_opts}</select></label><label>{e(x("c_period_s", lang))}<input name="new_ps"></label><label>{e(x("c_period_e", lang))}<input name="new_pe"></label></div><label>{e(x("c_unknownq", lang))}<input name="new_unknown" style="width:100%"></label></fieldset>')
    bbs = hid("pid", pid) + hid("sc", c["id"]) + hid("rev", c["revision"]) + hid("latest", R.ResearchStore(desk.root).history(c["id"])[-1]["revision"])   # R0339-IR-04
    edit_form = f'<form method="post" action="{e(K.href("/project/calendar/save", lang, {}))}">{hid("csrf", csrf)}{bbs}<div class="tw" tabindex="0"><table><thead><tr><th scope="col">{e(x("c_event", lang))}</th><th scope="col">{e(x("c_date", lang))}</th><th scope="col">{e(x("c_amount", lang))}</th><th scope="col">{e(x("c_status", lang))}</th></tr></thead><tbody>{edit}</tbody></table></div>{addr}<p class="mut">{e(x("c_notes", lang))}</p><button name="mode" value="revise">{e(x("c_saverev", lang))}</button> <button name="mode" value="alternative" class="sec">{e(x("c_savealt", lang))}</button></form>'
    out.append(f'<section><h2>{e(x("c_edit", lang))}</h2>{edit_form}</section>')
    hist = R.ResearchStore(desk.root).history(c["id"]); others = [r for r in _schedules(desk, rec) if r["id"] != c["id"]]
    out.append(f'<section><h2>{e(x("c_versions", lang))}</h2><ul class=c>' + "".join(f'<li>{a("/project/calendar", lang, "v" + str(r["revision"]), pid=pid, sc=r["id"], rev=r["revision"])}</li>' for r in hist) + "".join(f'<li>{a("/project/calendar", lang, r["name"], pid=pid, sc=r["id"])}</li>' for r in others) + "</ul></section>")
    out.append(f'<p>{a("/project/explore", lang, x("c_explore", lang), pid=pid, sc=c["id"], rev=c["revision"])}</p>' + _new_calendar(lang, pid, csrf, q) + V._back(lang, pid))
    return shell(lang, f'{x("c_title", lang)}{_frtypo.colon(lang)} {head}', "".join(out), q, flash=flash)


# R03-45 zd (order §12): the first unmet payment explained (paycal.first_unmet; derived, nothing stored). French: ’ and U+00A0 before ; :
FU_W = {"en": {"h": "Why it is not met", "line": "{label} ({use}) on {date}: required {req}; cash that may pay it when due {avail} ({accts}); paid {paid}; short {short}.",
               "held": "Controlling restriction: {acct} holds {amt} that may not pay {use} (it may pay: {uses}; basis: {basis}).",
               "none_held": "No other cash was held when it was due: the shortfall is not caused by a restriction.",
               "other_paid": "In the other tested order ({order}) it is paid in full.", "other_short": "In the other tested order ({order}) it is short {short}.",
               "chron": "How the cash that may pay it reached that point ({order})", "c_date": "Date", "c_event": "Event", "c_change": "Change", "c_after": "Cash that may pay it, after",
               "opening": "Opening balance", "none": "none",
               "basis": {"CONTRACT": "contract", "SOURCE_DISCLOSED": "disclosed by the source", "SCENARIO_POLICY": "scenario policy", "IMPLEMENTATION_LIMIT": "model limit, not a source restriction"},
               "order": {"PAYMENTS_FIRST": "payments before receipts", "RECEIPTS_FIRST": "receipts before payments"}},
         "fr": {"h": "Pourquoi il n’est pas couvert", "line": "{label} ({use}) le {date}\u00a0: requis {req}\u00a0; trésorerie qui peut le payer à l’échéance {avail} ({accts})\u00a0; payé {paid}\u00a0; manque {short}.",
                "held": "Restriction déterminante\u00a0: {acct} détient {amt} qui ne peut pas payer {use} (usages permis\u00a0: {uses}\u00a0; base\u00a0: {basis}).",
                "none_held": "Aucune autre trésorerie n’était détenue à l’échéance\u00a0: le manque ne vient pas d’une restriction.",
                "other_paid": "Dans l’autre ordre testé ({order}), il est payé en totalité.", "other_short": "Dans l’autre ordre testé ({order}), le manque est de {short}.",
                "chron": "Comment la trésorerie qui peut le payer en est arrivée là ({order})", "c_date": "Date", "c_event": "Événement", "c_change": "Variation", "c_after": "Trésorerie qui peut le payer, après",
                "opening": "Solde d’ouverture", "none": "aucun",
                "basis": {"CONTRACT": "contrat", "SOURCE_DISCLOSED": "publié par la source", "SCENARIO_POLICY": "politique de scénario", "IMPLEMENTATION_LIMIT": "limite du modèle, pas une restriction de la source"},
                "order": {"PAYMENTS_FIRST": "paiements avant encaissements", "RECEIPTS_FIRST": "encaissements avant paiements"}}}


def _first_unmet_html(cal, run, lang) -> str:
    """R03-45 zd: date, required, cash that may pay it when due, paid, shortfall, the controlling restriction, the other tested order and the
    chronology of the eligible accounts. A failure to explain never stops the page."""
    try:
        fu = PC.first_unmet(cal, run)
    except DeltaRefusal:
        return ""
    if not fu:
        return ""
    t = FU_W["fr" if lang == "fr" else "en"]; n_ = lambda v: num(v, lang)  # noqa: E731
    out = [f'<div class="fu" data-first-unmet-explained="{e(fu["id"])}" data-eligible-available="{e(fu["eligible_available"])}" data-shortfall="{e(fu["shortfall"] or "")}">',
           f'<p><b>{e(t["h"])}{_frtypo.colon(lang)}</b> ' + e(t["line"].format(label=fu["label"] or fu["id"], use=fu["use"] or "", date=fu["date"], req=n_(fu["required"]), avail=n_(fu["eligible_available"]),
                                                                       accts=", ".join(fu["eligible_accounts"]) or t["none"], paid=n_(fu["paid"]), short=n_(fu["shortfall"]))) + "</p>"]
    for h_ in fu["held_not_eligible"]:
        out.append(f'<p data-controlling-restriction="{e(h_["account"])}">' + e(t["held"].format(acct=h_["account"], amt=n_(h_["amount"]), use=fu["use"] or "", uses=", ".join(h_["allowed_uses"]) or t["none"],
                                                                                          basis=t["basis"].get(h_["restriction_basis"], h_["restriction_basis"] or t["none"]))) + "</p>")
    if not fu["held_not_eligible"]:
        out.append(f'<p data-controlling-restriction="">{e(t["none_held"])}</p>')
    for o, v in fu["other_orders"].items():
        out.append(f'<p class="mut">{e((t["other_paid"] if v["shortfall"] in (None, "0") else t["other_short"]).format(order=t["order"].get(o, o), short=n_(v["shortfall"])))}</p>')
    rows = [[e(c_["date"] or ""), e(t["opening"] if c_["kind"] == "opening" else (c_.get("label") or c_["id"])), e(n_(c_["change"]) if c_["change"] is not None else ""), e(n_(c_["eligible_after"]))] for c_ in fu["chronology"]]
    out.append(K.table(t["chron"].format(order=t["order"].get(fu["order"], fu["order"])), [t["c_date"], t["c_event"], t["c_change"], t["c_after"]], rows, numeric_from=2))
    return "".join(out) + "</div>"


def _cash_kind_html(cal, run, lang) -> str:
    """R03-44 yc: one of six kinds of cash answer (cashkind.calendar_kind; derived, nothing stored). A failure to classify never stops the page."""
    from v9.delta import cashkind as CKD
    try:
        return CKD.html(CKD.calendar_kind(cal, run), lang)
    except DeltaRefusal:
        return ""


def _new_calendar(lang, pid, csrf, q=None):
    """R03-45 zg (ZG-D10): a refused form (and its language switch) shows what the customer typed instead of an empty form."""
    def g(k, d=""):
        v = (q or {}).get(k); v = v[0] if isinstance(v, list) and v else v
        return K.esc_exact(v if isinstance(v, str) and v else d)
    return f'<section><h2>{e(x("c_new", lang))}</h2>' + fm("/project/calendar/new", lang, hid("pid", pid) + f'<div class="grid"><label>{e(x("c_lbl", lang))}<input name="label" value="{g("label")}" required></label><label>{e(x("c_ccy", lang))}<input name="currency" value="{g("currency", "CAD")}" required></label><label>{e(x("c_unit", lang))}<input name="unit" value="{g("unit", "CAD millions")}" required></label><label>{e(x("c_open", lang))}<input name="opening" value="{g("opening")}" required></label></div>', csrf, button=x("c_create", lang)) + "</section>"


# ---------------------------------------------------------------- frontier
UNSUPPORTED = {"en": {"WRONG_UNIT": "wrong unit", "NO_RECORDED_INTERVAL": "no values were given to test", "CONDITIONAL_DEPENDENCY": "depends on a condition or recurrence", "NO_SUCH_ITEM": "no such item", "FIELD_NOT_SUPPORTED": "this field cannot be explored"}, "fr": {"WRONG_UNIT": "mauvaise unité", "NO_RECORDED_INTERVAL": "aucune valeur à tester", "CONDITIONAL_DEPENDENCY": "dépend d'une condition ou d'une récurrence", "NO_SUCH_ITEM": "élément inconnu", "FIELD_NOT_SUPPORTED": "ce champ ne peut être exploré"}}


def v_explore(desk, lang, q, csrf, flash=None):
    rec = _rec(desk, q); pid = rec["id"]; out = [f'<p>{e(x("f_lead", lang))}</p>']; store = R.ResearchStore(desk.root)
    if q1(q, "fr"):
        fr = store.get(q1(q, "fr")); out.append(_frontier_html(desk, lang, q, rec, fr, csrf)); out.append(V._back(lang, pid)); return shell(lang, x("f_title", lang), "".join(out), q, flash=flash)
    c = _calendar_rec(desk, q, rec)
    if c is None:
        out.append(f'<p>{e(x("f_needcal", lang))}</p>' + V._back(lang, pid)); return shell(lang, x("f_title", lang), "".join(out), q, flash=flash)
    items = "".join(f'<option value="{K.esc_exact(i["id"])}">{e(i.get("label") or i["id"])}</option>' for i in c["body"]["items"])
    out.append(fm("/project/explore/run", lang, hid("pid", pid) + hid("sc", c["id"]) + hid("rev", c["revision"]) + f'<div class="grid"><label>{e(x("f_item", lang))}<select name="item">{items}</select></label><label>{e(x("f_field", lang))}<select name="fld"><option value="amount">{e(x("f_amount", lang))}</option><option value="date">{e(x("f_date", lang))}</option></select></label><label>{e(x("f_vals", lang))}<input name="vals" required value="{K.esc_exact(q1(q, "vals"))}"></label><label>{e(x("f_op", lang))}<select name="opv"><option value="&gt;=">&gt;=</option><option value="&gt;">&gt;</option></select></label><label>{e(x("f_thr", lang))}<input name="thr" value="{K.esc_exact(q1(q, "thr") or "0")}"></label><label>{e(x("f_cap", lang))}<input name="cap" value="{K.esc_exact(q1(q, "cap") or "100")}"></label></div><fieldset><legend>{e(x("f_second", lang))}</legend><div class="grid"><label>{e(x("f_item", lang))}<select name="item2"><option value=""></option>{items}</select></label><label>{e(x("f_field", lang))}<select name="fld2"><option value="amount">{e(x("f_amount", lang))}</option><option value="date">{e(x("f_date", lang))}</option></select></label><label>{e(x("f_vals", lang))}<input name="vals2" value="{K.esc_exact(q1(q, "vals2"))}"></label></div></fieldset>', csrf, button=x("f_run", lang)))
    saved = [r for r in store.current("FRONTIER") if r["body"].get("project") == pid]
    if saved:
        out.append(f'<section><h2>{e(x("f_saved", lang))}</h2><ul class=c>' + "".join(f'<li>{a("/project/explore", lang, r["name"], pid=pid, fr=r["id"])}</li>' for r in saved) + "</ul></section>")
    out.append(V._back(lang, pid))
    return shell(lang, x("f_title", lang), "".join(out), q, flash=flash)


def _frontier_html(desk, lang, q, rec, fr, csrf):
    res = fr["body"]["result"]; pid = rec["id"]; cur = F.is_current(desk, fr); out = []
    if not cur["current"]:
        out.append(f'<p class="una" role="alert">{e(x("f_stale", lang))}</p>')
    cref = fr["body"].get("calendar") or {}                                       # R03-42 wa (R0341-FX-01): the explored calendar's undeclared quotation
    try:
        crec = R.ResearchStore(desk.root).get(cref["id"], cref.get("rev")) if cref.get("id") else None
    except DeltaRefusal:
        crec = None
    if crec is not None:
        from v9.delta import fxdisclose as FXD
        out.append(FXD.note_html(crec["body"], lang, name=crec["name"], href=L("/project/calendar", lang, pid=pid, sc=crec["id"], rev=crec["revision"])))
    out.append(f'<p>{e(x("f_summary", lang).format(n=res["evaluated"], t=res["total_grid"], h=res["holds"], u=res["unevaluated"]))} {e(x("f_interior", lang))}</p>')
    if res["stop"] == "SEARCH_LIMIT_REACHED":
        out.append(f'<p class="una">{e(x("f_limit", lang))}</p>')
    if res["unsupported"]:
        out.append(f'<p class="una">{e(x("f_unsupported", lang))}{_frtypo.colon(lang)} ' + "; ".join(e(f'{u["item"]}: {UNSUPPORTED[("fr" if lang == "fr" else "en")].get(u["reason"], u["reason"])}') for u in res["unsupported"]) + "</p>")
    bd = res["boundaries"]
    if bd.get("available"):
        for ch in bd["changes"]:
            out.append(f'<p>{e(x("f_change", lang))} {e(ch["between"][0])} / {e(ch["between"][1])}</p>')
        if not bd["monotonic_within_tested_points"]:
            out.append(f'<p class="una">{e(x("f_nomono", lang))}</p>')
    rows = []
    for p in res["points"]:
        op = fm("/project/explore/open", lang, hid("pid", pid) + hid("fr", fr["id"]) + hid("pt", p["point"]), csrf, button=x("f_openpt", lang), cls="sec")
        rows.append([e(", ".join(str(k.split(".")[0]) + " = " + str(v) for k, v in p["inputs"].items())), e(st_(p["status"], lang)), e(num(p["slack"], lang) if p["slack"] is not None else "—"), e((p["first_failure"] or {}).get("date") or "—"), e(num(p["aggregate_end"], lang)), op])
    out.append(K.table(x("f_results", lang), [x("f_item", lang), x("f_status", lang), x("f_slack", lang), x("f_fail", lang), x("f_end", lang), ""], rows, numeric_from=2))
    out.append(tech(lang, f'<p class="mut">{e(fr["id"])} · {e(fr["body"]["cache_key"][:16])} · calendar {e(fr["body"]["calendar"])}</p>'))
    return "".join(out)


# R03-44 yf (order §15): the work plan is ranked by effect on the conclusion and says which value flips it. Presentation only: the saved
# evaluation (yuclaw.work-plan/1) is read as stored; nothing new is saved.
RANK_T = {"en": {"alone": "Alone, ‘{label}’ gives: {st} (margin {m}); as drafted: {st0} (margin {m0}).",
                 "with": "It flips the result together with other answers, for example {others}: {sa} (margin {ma}) with ‘{la}’, {sb} (margin {mb}) with ‘{lb}’.",
                 "asis": "as drafted", "rank_note": "Ranked by effect on the conclusion: questions that can change the result first (one that changes it alone before one that changes it only with others), then margin-only, then no effect, then untested. Not by the number of missing fields.",
                 "MARGIN_ONLY": "Changes the tightest margin only; not the result", "END_BALANCE_ONLY": "Changes only the end balance; not the result"},
          "fr": {"alone": "Seule, «\u00a0{label}\u00a0» donne\u00a0: {st} (marge {m})\u00a0; telle que rédigée\u00a0: {st0} (marge {m0}).",
                 "with": "Elle renverse le résultat avec d’autres réponses, par exemple {others}\u00a0: {sa} (marge {ma}) avec «\u00a0{la}\u00a0», {sb} (marge {mb}) avec «\u00a0{lb}\u00a0».",
                 "asis": "telle que rédigée", "rank_note": "Classement selon l’effet sur la conclusion\u00a0: d’abord les questions qui peuvent changer le résultat (celle qui le change seule avant celle qui ne le change qu’avec d’autres), puis celles qui ne changent que la marge, puis sans effet, puis non testées. Pas selon le nombre de champs manquants.",
                 "MARGIN_ONLY": "Ne change que la marge la plus serrée\u00a0; pas le résultat", "END_BALANCE_ONLY": "Ne change que le solde final\u00a0; pas le résultat"}}
_CAT_ORDER = ("STRUCTURAL_BLOCKER", "CAN_CHANGE_RESULT", "MARGIN_ONLY", "NO_MODELED_EFFECT", "NOT_ANALYSED")


def _plan_rank(tasks, ev):
    """Display order: the evaluation's category (effect), then a question whose answer flips the result alone, then the order added."""
    qs = {q["id"]: q for q in (ev or {}).get("questions") or []}
    def key(ix_t):
        ix, t = ix_t; q = qs.get(t["id"])
        if q is None:
            return (len(_CAT_ORDER), 1, ix)
        alone = (q.get("interaction") or {}).get("one_at_a_time_status_change")
        return (_CAT_ORDER.index(q["category"]) if q["category"] in _CAT_ORDER else len(_CAT_ORDER), 0 if alone else 1, ix)
    return [t for _ix, t in sorted(enumerate(tasks), key=key)]


def _plan_effect_html(t, ev, tasks, lang):
    """One change at a time from the current reading (read from the stored rows), and for a joint-only question one combination where it flips."""
    L_ = "fr" if lang == "fr" else "en"; T_ = RANK_T[L_]; rows = (ev or {}).get("rows") or []; out = []
    if not rows or t["id"] not in rows[0]["assignment"]:
        return ""
    ids = sorted(rows[0]["assignment"]); asis = {i: "asis" for i in ids}; by = {tuple(sorted(r["assignment"].items())): r for r in rows}
    r0 = by.get(tuple(sorted(asis.items()))); labels = {(t_["id"], a_["id"]): a_["label"] for t_ in tasks for a_ in t_.get("alternatives") or []}
    lab = lambda tid, aid: T_["asis"] if aid == "asis" else labels.get((tid, aid), aid)  # noqa: E731
    for a_ in t.get("alternatives") or []:
        r1 = by.get(tuple(sorted(dict(asis, **{t["id"]: a_["id"]}).items())))
        if r0 and r1:
            out.append(f'<br><span class="mut" data-alone-task="{K.esc_exact(t["id"])}" data-alone-status="{K.esc_exact(r1["status"])}" data-alone-margin="{K.esc_exact(r1["margin"])}">'
                       f'{e(T_["alone"].format(label=a_["label"], st=st_(r1["status"], lang), m=num(r1["margin"], lang), st0=st_(r0["status"], lang), m0=num(r0["margin"], lang)))}</span>')
    q = next((q for q in ev.get("questions") or [] if q["id"] == t["id"]), None); w_ = (q or {}).get("witness")
    if q and (q.get("interaction") or {}).get("joint_only") and w_:
        oth = [f'{k} = {lab(k, v)}' for k, v in sorted(w_["a"]["assignment"].items()) if k != t["id"] and v != "asis"]
        out.append(f'<br><span class="mut" data-witness-task="{K.esc_exact(t["id"])}">' + e(T_["with"].format(others="; ".join(oth) or T_["asis"], sa=st_(w_["a"]["status"], lang), ma=num(w_["a"].get("margin"), lang), la=lab(t["id"], w_["a"]["assignment"][t["id"]]),
                                                                                                   sb=st_(w_["b"]["status"], lang), mb=num(w_["b"].get("margin"), lang), lb=lab(t["id"], w_["b"]["assignment"][t["id"]]))) + "</span>")
    return "".join(out)


# R03-45 zf (order s23, ZF-D04/ZF-D05): the ranking says what it was computed on, and says when that is no longer the current record.
PLAN_BASIS_T = {"en": {"basis": "Ranked on calendar ‘{name}’ revision {rev} with the alternatives listed below.",
                       "stale_cal": "New evidence since this ranking: calendar ‘{name}’ is now at revision {now} (the ranking used revision {rev}). The ranking below is the earlier one, kept as it was; test the alternatives again to rank on the current calendar.",
                       "stale_missing": "The calendar this ranking was computed on can no longer be read. The ranking below is the earlier one; test the alternatives again on a current calendar.",
                       "stale_tasks": "Source questions were added or parked since this ranking: {ids}. They are not ranked yet; test the alternatives again.",
                       "doc": "Linked document", "doc_open": "open it at its archived copy", "doc_none": "not among this project’s documents (cited, on the shelf or pinned); add it to the shelf to open it here"},
                "fr": {"basis": "Classement calculé sur le calendrier « {name} » révision {rev}, avec les alternatives ci-dessous.",
                       "stale_cal": "Nouvelle information depuis ce classement : le calendrier « {name} » est maintenant à la révision {now} (le classement a utilisé la révision {rev}). Le classement ci-dessous est l’ancien, conservé tel quel ; testez de nouveau les alternatives pour classer sur le calendrier actuel.",
                       "stale_missing": "Le calendrier sur lequel ce classement a été calculé ne peut plus être lu. Le classement ci-dessous est l’ancien ; testez de nouveau les alternatives sur un calendrier actuel.",
                       "stale_tasks": "Des questions de source ont été ajoutées ou mises de côté depuis ce classement : {ids}. Elles ne sont pas encore classées ; testez de nouveau les alternatives.",
                       "doc": "Document lié", "doc_open": "l’ouvrir dans sa copie archivée", "doc_none": "ne fait pas partie des documents de ce projet (cités, sur l’étagère ou épinglés) ; ajoutez-le à l’étagère pour l’ouvrir ici"}}


def _plan_basis_html(desk, rec, pr, lang) -> str:
    """Read-time only (nothing stored): which calendar revision the stored ranking used, and whether the project's calendar (the revision
    the project holds now; its latest when the project names none) or the task list changed since."""
    T_ = PLAN_BASIS_T["fr" if lang == "fr" else "en"]; b = pr["body"]; ev = b.get("evaluation"); cal = b.get("calendar") or {}
    if not ev or not cal.get("id"):
        return ""
    out = []; st = R.ResearchStore(desk.root)
    pin = next((m for m in rec["body"]["members"] if m["kind"] == "SCHEDULE" and m["id"] == cal["id"]), None)
    try:
        hist = st.history(cal["id"]); now = next((h for h in hist if pin and pin.get("rev") is not None and str(h.get("revision")) == str(pin["rev"])), hist[-1]); name = now.get("name") or cal["id"]
    except (DeltaRefusal, IndexError, KeyError, OSError, ValueError):
        return f'<p class="una" role="status" data-plan-stale="CALENDAR_UNREADABLE">{e(T_["stale_missing"])}</p>'
    out.append(f'<p class="mut" data-plan-basis="{K.esc_exact(cal["id"])}@{K.esc_exact(cal.get("rev"))}">{e(T_["basis"].format(name=name, rev=cal.get("rev")))}</p>')
    if str(now.get("revision")) != str(cal.get("rev")):
        out.append(f'<p class="una" role="status" data-plan-stale="CALENDAR_REVISED" data-plan-calendar-now="{K.esc_exact(now.get("revision"))}">{e(T_["stale_cal"].format(name=name, now=now.get("revision"), rev=cal.get("rev")))}</p>')
    done = {q_["id"] for q_ in ev.get("questions") or []}; live = {t["id"] for t in b.get("tasks") or [] if t.get("status") != "PARKED"}
    if done != live:
        ids = ", ".join(sorted(done ^ live, key=lambda k_: (len(k_), k_)))
        out.append(f'<p class="una" role="status" data-plan-stale="TASKS_CHANGED">{e(T_["stale_tasks"].format(ids=ids))}</p>')
    return "".join(out)


def _plan_doc_html(desk, rec, t, lang, docs) -> str:
    """A task's linked document pin leads somewhere: its archived copy when the project refers to it, else what to do."""
    sha = (t.get("candidate") or "").strip()
    if not sha:
        return ""
    T_ = PLAN_BASIS_T["fr" if lang == "fr" else "en"]; d_ = docs.get(sha)
    if d_ and d_.get("url"):
        return f'<br><span class="mut" data-plan-doc="{K.esc_exact(sha)}">{e(T_["doc"])}{_frtypo.colon(lang)} <a href="{e(K.href("/source", lang, {"url": d_["url"], "sha": sha}))}">{e(T_["doc_open"])}</a> ({e(sha[:12])})</span>'
    return f'<br><span class="una" data-plan-doc="{K.esc_exact(sha)}" data-plan-doc-state="NOT_IN_PROJECT">{e(T_["doc"])} {e(sha[:12])}{_frtypo.colon(lang)} {e(T_["doc_none"])}</span>'


# ---------------------------------------------------------------- plan
def _plan(desk, rec):
    m = next((m for m in rec["body"]["members"] if m["kind"] == "WORKPLAN"), None)
    return R.ResearchStore(desk.root).get(m["id"]) if m else None


def v_plan(desk, lang, q, csrf, flash=None):
    rec = _rec(desk, q); pid = rec["id"]; pr = _plan(desk, rec); out = [f'<p>{e(x("p_lead", lang))} {e(x("p_no_contact", lang))}</p>']; c = _calendar_rec(desk, q, rec)
    purposes = x("purposes", lang)
    addf = fm("/project/plan/add", lang, hid("pid", pid) + f'<div class="grid"><label>{e(x("p_field", lang))}<input name="field" required></label><label>{e(x("p_doc", lang))}<input name="document" required></label><label>{e(x("p_aff", lang))}<input name="affects" required></label><label>{e(x("p_purpose", lang))}<select name="purpose">' + "".join(f'<option value="{K.esc_exact(k)}">{e(v)}</option>' for k, v in purposes.items()) + f'</select></label></div><label>{e(x("p_alt", lang))}<textarea name="alts" rows="3" style="width:100%"></textarea></label>', csrf, button=x("p_add", lang))
    if pr is None:
        out.append(f'<p>{e(x("p_none", lang))}</p>' + addf + V._back(lang, pid)); return shell(lang, x("p_title", lang), "".join(out), q, flash=flash)
    ev = pr["body"].get("evaluation"); cons = (ev or {}).get("consequences") or {}; rows = []
    if c is not None:                                                             # R03-44 yc (XF1-PAYCAL-ACCT-CCY-01): the evaluated calendar's read-time notes
        from v9.delta import fxdisclose as FXD
        out.append(FXD.note_html(c["body"], lang, name=c["name"], href=L("/project/calendar", lang, pid=pid, sc=c["id"], rev=c["revision"])))
    qcat = {q_["id"]: q_ for q_ in (ev or {}).get("questions") or []}
    out.append(_plan_basis_html(desk, rec, pr, lang))                                  # R03-45 zf (ZF-D04)
    docs = V._project_docs(desk, rec) if any(t_.get("candidate") for t_ in pr["body"]["tasks"]) else {}
    for rank, t in enumerate(_plan_rank(pr["body"]["tasks"], ev), 1):
        c_ = cons.get(t["id"]) or {"kind": "UNTESTED"}
        expl = (qcat.get(t["id"]) or {}).get("explanation") if c_["kind"] == "CHANGES_ENDPOINT_ONLY" else None          # R03-44 yf: say 'earlier failure' only when there is one
        ctext = RANK_T["fr" if lang == "fr" else "en"][expl] if expl in ("MARGIN_ONLY", "END_BALANCE_ONLY") else x("cons", lang).get(c_["kind"], c_["kind"])
        act = fm("/project/plan/edit", lang, hid("pid", pid) + hid("t_id", t["id"]) + hid("status", "PARKED" if t["status"] != "PARKED" else "OPEN"), csrf, button=x("p_reopen" if t["status"] == "PARKED" else "p_park", lang), cls="sec")
        note = fm("/project/plan/edit", lang, hid("pid", pid) + hid("t_id", t["id"]) + f'<label class="mut">{e(x("p_note", lang))}<input name="note" value="{K.esc_exact(t["note"])}"></label>', csrf, button=x("p_save", lang), cls="sec")
        link = fm("/project/plan/edit", lang, hid("pid", pid) + hid("t_id", t["id"]) + f'<label class="mut">{e(x("p_link", lang))}<input name="candidate" pattern="[0-9a-f]{{64}}?" value="{K.esc_exact(t["candidate"] or "")}"></label>', csrf, button=x("p_save", lang), cls="sec")
        rows.append([f'<span data-rank="{rank}" data-task="{K.esc_exact(t["id"])}" data-effect="{K.esc_exact((qcat.get(t["id"]) or {}).get("category", "NOT_EVALUATED"))}">{rank}.</span> ' + e(t["field"]), e(t["document"]), e(t["affects"]),
                     e(ctext) + (f'<br><span class="mut">{e(x("p_tested", lang).format(n=c_["domain"]["tested"], t=c_["domain"]["total"]))}</span>' if c_.get("domain") else "") + _plan_effect_html(t, ev, pr["body"]["tasks"], lang) + _plan_doc_html(desk, rec, t, lang, docs), e(st_(t["status"], lang)), act + note + link])
    if ev:
        out.append(f'<p class="mut" data-rank-basis="EFFECT_ON_CONCLUSION">{e(RANK_T["fr" if lang == "fr" else "en"]["rank_note"])}</p>')
    out.append(K.table(x("p_title", lang), [x("p_field", lang), x("p_doc", lang), x("p_aff", lang), x("p_cons", lang), x("p_status", lang), ""], rows, numeric_from=9))
    if ev and ev.get("interactions"):
        out.append(f'<section><h2>{e(x("p_inter", lang))}</h2><ul class=c>' + "".join(f'<li data-together="{K.esc_exact(" ".join(sorted(i["tasks"], key=lambda k_: (len(k_), k_))))}">{e(x("p_inter_txt", lang).format(a=i["tasks"][0], b=i["tasks"][1], x=num(i["a_alone"], lang), y=num(i["b_alone"], lang), z=num(i["both"], lang)))}</li>' for i in ev["interactions"]) + "</ul></section>")
    if ev and ev.get("untested_interactions"):
        out.append(f'<p class="una">{e(x("p_untested", lang))}</p>')
    if c is not None:
        out.append(fm("/project/plan/evaluate", lang, hid("pid", pid) + hid("sc", c["id"]) + hid("rev", c["revision"]) + f'<div class="grid"><label>{e(x("f_op", lang))}<select name="opv"><option value="&gt;=">&gt;=</option><option value="&gt;">&gt;</option></select></label><label>{e(x("f_thr", lang))}<input name="thr" value="0"></label><label>{e(x("f_cap", lang))}<input name="cap" value="256"></label></div>', csrf, button=x("p_eval", lang)))
    else:
        out.append(f'<p class="mut">{e(x("p_needcal", lang))}</p>')
    out.append(f'<p>{a("/project/plan.csv", lang, x("p_export", lang) + " CSV", pid=pid)} · {a("/project/plan.json", lang, x("p_export", lang) + " JSON", pid=pid)}</p>' + addf + V._back(lang, pid))
    return shell(lang, x("p_title", lang), "".join(out), q, flash=flash)


# ---------------------------------------------------------------- batch
UNATTACHED_T = {"en": "Draft checkpoint {ids} was written by that attempt but is not part of the project. Saving this same preview again completes that attempt with the same checkpoint (no second checkpoint is written).",
                "fr": "Le point de contrôle provisoire {ids} a été écrit par cette tentative mais ne fait pas partie du projet. Enregistrer de nouveau ce même aperçu termine cette tentative avec le même point de contrôle (aucun second point de contrôle n’est écrit)."}


def _with_refusal_code(page, code):
    """R03-44 yf (XA-INT-B4): every refused project write carries its typed code on the refusal line (data-refusal, the R03-39 W02 contract),
    like the other refusal pages; the visible text is unchanged."""
    b = page if isinstance(page, bytes) else str(page).encode("utf-8")
    return b.replace(b'<p class="flash" role="alert">', b'<p class="flash" role="alert" data-refusal="' + K.esc(code).encode("utf-8") + b'">', 1)


def v_batch(desk, lang, q, csrf, flash=None):
    rec = _rec(desk, q); pid = rec["id"]; rows = rec["body"].get("batch_draft") or []; out = [f'<p>{e(x("m_lead", lang))}</p>']; int_ = BA.interrupted_state(desk, rec)
    if int_:
        out.append(f'<p class="una" role="alert">{e(x("m_interrupt", lang))}</p>' + tech(lang, f'<p class="mut">{e(int_["op_id"])} · {e(int_["state"])}</p>'))
        if int_.get("unattached_checkpoints"):                                  # R03-44 yf (XA-INT-B8b): the stopped attempt's checkpoint is named, never silent
            ids_ = ", ".join(int_["unattached_checkpoints"])
            out.append(f'<p class="una" data-unattached-checkpoints="{K.esc_exact(ids_)}">{e(UNATTACHED_T["fr" if lang == "fr" else "en"].format(ids=ids_))}</p>')
    sel = q.get("mr")
    sel = [s_ for s_ in (sel if isinstance(sel, list) else ([sel] if sel else [])) if s_] or None
    if len(sel or []) == 1 and "," in sel[0]:
        sel = [s_ for s_ in sel[0].split(",") if s_]
    q2 = dict(q, mr=[",".join(sel)]) if sel else q
    scs = _schedules(desk, rec); targets = "".join(f'<option value="{K.esc_exact(s_["id"])}">{e(s_["name"])}</option>' for s_ in scs); docs = V._project_docs(desk, rec); srcs = '<option value="">—</option>' + "".join(f'<option value="{K.esc_exact(k)}">{e((d["url"] or k)[-40:])}</option>' for k, d in sorted(docs.items()))
    out.append(fm("/project/batch/add", lang, hid("pid", pid) + f'<div class="grid"><label>{e(x("m_target", lang))}<select name="target">{targets}</select></label><label>{e(x("m_item", lang))}<input name="item" required></label><label>{e(x("m_field", lang))}<select name="field"><option value="amount">{e(x("f_amount", lang))}</option><option value="date">{e(x("f_date", lang))}</option></select></label><label>{e(x("m_new", lang))}<input name="new" required></label><label>{e(x("m_src", lang))}<select name="source">{srcs}</select></label><label>{e(x("c_period_s", lang))}<input name="ps"></label><label>{e(x("c_period_e", lang))}<input name="pe"></label></div>', csrf, button=x("m_add", lang)))
    if rows:
        p = BA.preview(desk, rec, rows, sel); out_rows = {r["id"]: r for r in p["rows"]}
        check = "".join(f'<label><input type="checkbox" name="mr" value="{K.esc_exact(r["id"])}"{" checked" if (sel is None or r["id"] in sel) else ""}> {e(r["id"])}: {e(r["item"])} = {e(r["new"])}</label>' for r in rows)
        out.append(fm("/project/batch", lang, hid("pid", pid) + f'<fieldset><legend>{e(x("m_rows", lang))}</legend>{check}</fieldset>', csrf, button=x("m_prev", lang), method="prg"))
        tbl = K.table(x("m_rows", lang), ["", x("m_item", lang), x("m_new", lang), x("m_out", lang), V.x("why", lang)], [[e(r["id"]), e(f'{r["target"]} / {r["item"]} / {r["field"]}'), e(r["new"]), e(x("m_outcomes", lang).get(r["outcome"], r["outcome"])), e((ROW_WHY_FR.get(r["outcome"], "") if lang == "fr" else r.get("why")) or "")] for r in p["rows"]], numeric_from=9)
        out.append(f'<section><h2>{e(x("m_comp", lang))}</h2>{tbl}<p class="{"mut" if p["composition"] == "ALL_VALID" else "una"}" role="status">{e(x("m_ok" if p["composition"] == "ALL_VALID" else "m_bad", lang))}</p></section>')
        qs = []
        for r in p["questions"]:
            fc_ = r["first_changed_checkpoint"]
            qs.append([e(r["name"]) + f' <span class="mut">v{e(r["rev"])}</span>', e(st_(r["old_status"], lang) + " · " + num(r["old_worst"]["aggregate_end"], lang)), e(st_(r["new_status"], lang) + " · " + num(r["new_worst"]["aggregate_end"], lang)), e(f'{fc_["event"]} · {fc_["date"]}' if fc_ else x("m_unaffected", lang))])
        out.append(K.table(x("m_questions", lang), [x("m_target", lang), x("m_old", lang), x("m_new_r", lang), x("m_first", lang)], qs, numeric_from=9) + f'<p class="mut">{e(x("m_noneq", lang))}</p>')
        from v9.delta import fxdisclose as FXD                                    # R03-44 yc (XF1-PAYCAL-ACCT-CCY-01): each target calendar's read-time notes
        out.append("".join(FXD.note_html(s_["body"], lang, name=s_["name"], href=L("/project/calendar", lang, pid=pid, sc=s_["id"], rev=s_["revision"])) for s_ in scs if s_["id"] in {r["target"] for r in rows}))
        sel_ids = sel if sel is not None else [r["id"] for r in rows]
        if p["composition"] == "ALL_VALID":
            out.append(fm("/project/batch/save", lang, hid("pid", pid) + hid("sel_ids", ",".join(sel_ids)) + hid("preview_id", p["preview_id"]) + f'<label>{e(x("k_note", lang))}<input name="note" style="width:100%"></label>', csrf, button=x("m_save", lang)))
    out.append(f'<p><a href="{e(L("/project/batch", lang, pid=pid))}">{e(V.x("cancel", lang))}</a></p>' + V._back(lang, pid))
    return shell(lang, x("m_title", lang), "".join(out), q2, flash=flash)


# ---------------------------------------------------------------- conflict queue
def _ctx(desk, sha, oid_, lang):
    """A compact view of the table around one cell, from the pinned document."""
    opened = SI.open_verified(desk.root, sha)
    if not opened or opened.get("raw") is None:
        return f'<p class="una">{e(x("s_missing", lang))}</p>'
    doc = TB.extract(opened["raw"]); _s, tno, rno, cno = P.parse_oid(oid_); t = next((t_ for t_ in doc["tables"] if t_["index"] == tno), None)
    if not t:
        return ""
    body = []
    for row in t["rows"][:40]:
        body.append(f'<tr{" class=chg" if row["row"] == rno else ""}><th scope="row">{e(row["label"])}</th>' + "".join(f'<td class="num">{("<b>" if row["row"] == rno and v["col"] == cno else "")}{e(v["parsed"]["raw"])}{("</b>" if row["row"] == rno and v["col"] == cno else "")}</td>' for v in row["values"]) + "</tr>")
    return f'<div class="tw" tabindex="0" role="region" aria-label="{e(x("q_ctx", lang))}"><table><caption>{e(t["caption"] or "")}</caption><tbody>{"".join(body)}</tbody></table></div>'


def v_conflicts(desk, lang, q, csrf, flash=None):
    rec = _rec(desk, q); pid = rec["id"]; que = CF.build(desk, rec); out = [f'<p>{e(x("q_lead", lang))}</p>']; kinds = x("q_kinds", lang); k_sel = q1(q, "k")
    if not que["items"]:
        out.append(f'<p>{e(x("q_none", lang))}</p>')
    else:
        rows = []
        for it in que["items"]:
            ind = x("q_same", lang) if it["origin"]["independent"] is False else x("q_ind", lang)
            rows.append([e(kinds[it["kind"]]), e(f'{it["group"]["entity"]} · {it["group"]["metric"]}'), e(it["a"]["observation"]["raw"]), e(it["b"]["observation"]["raw"]), e(ind) + (f'<br><span class="una">{e(x("q_after", lang))}</span>' if it["after_cutoff"] else ""), a("/project/conflicts", lang, x("q_open", lang), pid=pid, k=it["key"])])
        out.append(K.table(x("q_title", lang), [x("q_kind", lang), V.x("entity", lang), x("q_a", lang), x("q_b", lang), x("q_origin", lang), ""], rows, numeric_from=9))
    it = next((i for i in que["items"] if i["key"] == k_sel), None)
    if it:
        col = lambda n, r_: f'<div><h3>{e(n)}</h3><p>{e(r_.get("url") or r_["sha"][:12])}</p><p class="mut">{e(V._period(r_["observation"].get("period"), lang))} · {e(r_["observation"].get("currency") or V.x("not_stated", lang))} × {e(r_["observation"].get("scale"))} · {e(V.x("available", lang))}{_frtypo.colon(lang)} {e(r_.get("published_at") or r_.get("retrieved_at") or V.x("not_stated", lang))}</p>{_ctx(desk, r_["sha"], r_["oid"], lang)}</div>'
        out.append(f'<section><h2>{e(kinds[it["kind"]])}</h2><div class="grid">{col(x("q_a", lang), it["a"])}{col(x("q_b", lang), it["b"])}</div>')
        out.append(f'<p>{a("/project/recon", lang, x("q_edit", lang), pid=pid, sel=it["a"]["oid"] + "," + it["b"]["oid"])}</p>')
        exps = "".join(f'<option value="{K.esc_exact(k_)}">{e(v_)}</option>' for k_, v_ in x("q_exps", lang).items())
        out.append(f'<p class="mut">{e(x("q_neither", lang))}</p>' + fm("/project/conflicts/explain", lang, hid("pid", pid) + hid("k", it["key"]) + f'<div class="grid"><label>{e(x("q_exk", lang))}<select name="kind">{exps}</select></label></div><label>{e(x("q_ext", lang))}<input name="text" style="width:100%" value="{K.esc_exact(q1(q, "text"))}"></label>', csrf, button=x("q_exs", lang)) + "</section>")
    ns = CF.notes(desk, rec)
    if ns:
        out.append(f'<section><h2>{e(x("q_notes", lang))}</h2><ul class=c>' + "".join(f'<li>{e(x("q_exps", lang)[n["body"]["kind"]])}: {e(n["body"]["text"])}</li>' for n in ns) + "</ul></section>")
    out.append(V._back(lang, pid))
    return shell(lang, x("q_title", lang), "".join(out), q, flash=flash)


# ---------------------------------------------------------------- workbook
def _questions(desk, rec):
    return [m for m in rec["body"]["members"] if m["kind"] == "QUESTION"]


def v_workbook(desk, lang, q, csrf, flash=None):
    rec = _rec(desk, q); pid = rec["id"]; out = [f'<p>{e(x("w_lead", lang))}</p>']; store = R.ResearchStore(desk.root); scs = _schedules(desk, rec); qs = _questions(desk, rec)
    qsel = q1(q, "tid") or (qs[0]["id"] if qs else ""); scsel = q1(q, "sc") or (scs[-1]["id"] if scs else "")
    report_first = bool(q1(q, "wf"))
    if qs and scs:
        st = TV.store_for(desk); m = next((m_ for m_ in qs if m_["id"] == qsel), qs[0]); r = st.get(m["id"], int(m["rev"]) if m.get("rev") else None); case = st.case(r["spec"]["case"]["digest"]); sc = next((s_ for s_ in scs if s_["id"] == scsel), scs[-1]); opts = '<option value=""></option>' + "".join(f'<option value="{K.esc_exact(i["id"])}">{e(i.get("label") or i["id"])}</option>' for i in sc["body"]["items"])
        try:
            names = [n for n in XU.flows(r["spec"], case)["values"] if n.startswith("IN_") or n == "OPENING"]
        except DeltaRefusal as exc:
            out.append(f'<p class="flash">{e(V.refusal(exc, lang))}</p>'); names = []
        mp = "".join(f'<label>{e(n)}<select name="map_{e(n)}">{opts}</select></label>' for n in names)
        out.append(f'<section><h2>{e(x("w_export", lang))}</h2>' + fm("/project/workbook/export", lang, hid("pid", pid) + f'<div class="grid"><label>{e(x("w_q", lang))}<select name="tid">' + "".join(f'<option value="{K.esc_exact(m_["id"])}">{e(m_["id"])}</option>' for m_ in qs) + f'</select></label><label>{e(x("m_target", lang))}<select name="sc">' + "".join(f'<option value="{K.esc_exact(s_["id"])}"{" selected" if s_["id"] == scsel else ""}>{e(s_["name"])}</option>' for s_ in scs) + f'</select></label></div><fieldset><legend>{e(x("w_map", lang))}</legend><div class="grid">{mp}</div></fieldset>', csrf, button=x("w_exp_btn", lang)) + "</section>")
    else:
        out.append(f'<p>{e(x("w_prepare", lang))}</p>')
    wf = q1(q, "wf")
    if wf:
        out.append(_inspect_html(desk, lang, q, rec, wf, csrf))
    exports = [r for r in store.current("WB_RETURN") if r["body"].get("kind") == "EXPORT" and r["body"]["project"] == pid]
    if exports:
        out.append(f'<section><h2>{e(x("w_exports", lang))}</h2><ul class=c>' + "".join(f'<li>{a("/project/workbook/file", lang, x("w_download", lang), pid=pid, wr=r["id"])} {e(r["body"]["file"])}</li>' for r in exports) + "</ul></section>")
    folder = WV.folders(desk)[0]; files = sorted(p.name for p in folder.glob("*.xlsx")) if folder.is_dir() else []
    out.append(f'<section><h2>{e(x("w_files", lang))}</h2>' + ("<ul class=c>" + "".join(f'<li>{a("/project/workbook", lang, x("w_inspect", lang), pid=pid, wf=n)} {e(n)}</li>' for n in files) + "</ul>" if files else f'<p>{e(x("w_nofile", lang))}</p>') + "</section>")
    out.append(V._back(lang, pid))
    return shell(lang, x("w_title", lang), "".join(out), q, flash=flash)


RET_ID = {"en": {"h": "Calendars already saved from this export", "row": "{sid} v{rev} “{name}” — edit {edit}", "open": "Open",
                  "other": "Saving this different edit creates a separate alternative calendar (a new identity) from {base} with {edit}. The calendars listed above stay unchanged; nothing replaces them.",
                  "same": "This same edit was already saved as {sid} v{rev}. Saving again opens that calendar; nothing new is written.",
                  "first": "Saving creates a new draft calendar from {base} with {edit}; {base} stays unchanged."},
          "fr": {"h": "Calendriers déjà enregistrés à partir de cet export", "row": "{sid} v{rev} « {name} » — modification {edit}", "open": "Ouvrir",
                  "other": "Enregistrer cette autre modification crée un calendrier de remplacement distinct (une nouvelle identité) à partir de {base} avec {edit}. Les calendriers listés ci-dessus restent inchangés ; rien ne les remplace.",
                  "same": "Cette même modification a déjà été enregistrée sous {sid} v{rev}. Enregistrer à nouveau ouvre ce calendrier ; rien de nouveau n’est écrit.",
                  "first": "Enregistrer crée un nouveau calendrier provisoire à partir de {base} avec {edit} ; {base} reste inchangé."}}


def _return_identities_html(lang, pid, p) -> str:
    """R03-44 yi (R0343-XW-06): before a returned workbook's edit is saved, name the calendars this export already produced (identity,
    name, edit) and say what saving will do: open the same-edit calendar, or create a separate alternative that replaces none of them."""
    T_ = RET_ID["fr" if lang == "fr" else "en"]; ed = lambda pairs: ", ".join(f"{n_} = {num(v_, lang)}" for n_, v_ in pairs)
    base = f'{p["schedule"]["id"]} v{p["schedule"]["rev"]}'; saved = ([p["same_edit_saved"]] if p.get("same_edit_saved") else []) + list(p.get("other_edits_saved") or [])
    out = ""
    if saved:
        out += (f'<section data-wb-return-existing="{len(saved)}"><h3>{e(T_["h"])}</h3><ul class=c>' + "".join(
            f'<li data-wb-return-calendar="{e(x_["schedule"])}">{e(T_["row"].format(sid=x_["id"], rev=x_["rev"], name=x_["name"], edit=ed(x_["edit"])))} '
            f'{a("/project/calendar", lang, T_["open"], pid=pid, sc=x_["id"], rev=x_["rev"])}</li>' for x_ in saved) + "</ul></section>")
    if p.get("same_edit_saved"):
        x_ = p["same_edit_saved"]; msg, kind = T_["same"].format(sid=x_["id"], rev=x_["rev"]), "SAME_EDIT_OPENS_SAVED"
    elif saved:
        msg, kind = T_["other"].format(base=base, edit=ed(p.get("edit") or [])), "SEPARATE_ALTERNATIVE"
    else:
        msg, kind = T_["first"].format(base=base, edit=ed(p.get("edit") or [])), "NEW_DRAFT"
    return out + f'<p data-wb-return-proposed="{kind}">{e(msg)}</p>'


def _inspect_html(desk, lang, q, rec, wf, csrf):
    pid = rec["id"]; wf = WV._safe(wf)
    try:
        data = WV.read_inbox(desk, wf)                                     # R03-21: bounded, no link followed
        ins = WR.inspect(desk, data, wf)
        if ins.get("state") != "UNMAPPED":
            WR.require_project(ins, pid)                                   # R03-49 wp: no preview or save from another project's page
    except DeltaRefusal as exc:
        return f'<p class="flash" role="alert">{e(V.refusal(exc, lang))}</p>'
    out = [f'<section><h2>{e(x("w_diff", lang))}{_frtypo.colon(lang)} {e(wf)}</h2><p class="mut">{e(x("w_recalc", lang))}</p>']
    if ins["state"] == "UNMAPPED":
        out.append(f'<p class="una" role="alert">{e(x("w_unmapped", lang))}</p></section>'); return "".join(out)
    out.append(f'<p>{e(x("w_mapped", lang))}{_frtypo.colon(lang)} {e(ins["export"]["export_id"])}</p>')
    if ins["changes"]:
        out.append(K.table(x("w_vals", lang), [x("w_cell", lang), "", x("w_was", lang), x("w_now", lang)], [[e(c["cell"]), e(c["name"]), e(num(c["old"], lang)), e(num(c["new"], lang))] for c in ins["changes"]], numeric_from=2))
    if ins["findings"]:
        out.append(K.table(x("w_other", lang), [x("w_cell", lang), "", x("w_was", lang), x("w_now", lang)], [[e(f.get("cell") or f.get("name")), e(find_(f["code"], lang)), e(json.dumps(f.get("was"), ensure_ascii=False) if f.get("was") is not None else ""), e(json.dumps(f.get("now"), ensure_ascii=False) if f.get("now") is not None else "")] for f in ins["findings"]], numeric_from=9))
    if ins["unsupported_additions"]:
        out.append(f'<p class="mut">{e(x("w_unsupported", lang))}{_frtypo.colon(lang)} {e(", ".join(ins["unsupported_additions"][:20]))}</p>')
    if ins["blocking"]:
        out.append(f'<p class="una" role="alert">{e(x("w_blocking", lang))}{e("; ".join(find_(c_, lang) for c_ in ins["blocking_codes"]))}</p>')
    else:
        out.append(f'<p class="mut">{e(x("w_clean", lang))}</p>')
    names_q = q.get("names"); chosen = [n for n in (names_q if isinstance(names_q, list) else ([names_q] if names_q else [])) if n]
    if not ins["blocking"] and ins["changes"]:
        ck = "".join(f'<label><input type="checkbox" name="names" value="{K.esc_exact(c["name"])}"{" checked" if c["name"] in chosen else ""}> {e(c["name"])}: {e(num(c["old"], lang))} → {e(num(c["new"], lang))}</label>' for c in ins["changes"])
        out.append(fm("/project/workbook", lang, hid("pid", pid) + hid("wf", wf) + f'<fieldset><legend>{e(x("w_choose", lang))}</legend>{ck}</fieldset>', csrf, button=x("w_prev", lang), method="get"))
    if chosen and not ins["blocking"]:
        try:
            p = WR.preview_scenario(desk, ins, chosen)
            from v9.delta import fxdisclose as FXD                              # R03-42 wa (R0341-FX-01): the returned workbook changes an undeclared calendar
            b_ = R.ResearchStore(desk.root).get(p["schedule"]["id"], p["schedule"]["rev"]); out.append(FXD.note_html(b_["body"], lang, name=b_["name"], href=L("/project/calendar", lang, pid=pid, sc=b_["id"], rev=b_["revision"])))
            ol = lambda w_: f'{w_["status"]}: {x("c_first", lang)} {(w_["worst"]["first_failure"] or {}).get("date") or "—"}, {x("c_short", lang)} {num((w_["worst"]["first_failure"] or {}).get("shortfall"), lang) if w_["worst"]["first_failure"] else "0"}; {x("c_arith", lang)}{_frtypo.colon(lang)} {num(w_["worst"]["aggregate_end"], lang)}'
            out.append(f'<h3>{e(x("w_old", lang))}</h3><p>{e(ol(p["old"]))}</p><h3>{e(x("w_new", lang))}</h3><p>{e(ol(p["new"]))}</p><ul class=c>' + "".join(f'<li>{e(x("w_replaced", lang))} {e(r_["item"])}: {e(num(r_["original"], lang))} → {e(num(r_["new"], lang))}</li>' for r_ in p["replaced"]) + f'</ul><p class="mut">{e(x("w_manual", lang))}</p>')
            out.append(_return_identities_html(lang, pid, p))                     # R03-44 yi (R0343-XW-06): existing and proposed calendar identities, before any save
            if p.get("stale"):                                                     # R03-42 wi (R0342-WI-03): no save from a superseded calendar revision
                out.append(f'<p class="una" role="alert" data-wb-return-stale="{e(p["stale"]["current"])}">{e(WR.STALE_TEXT["fr" if lang == "fr" else "en"].format(a=p["stale"]["export_based_on"], b=p["stale"]["current"]))}</p>')
            else:
                out.append(fm("/project/workbook/save", lang, hid("pid", pid) + hid("wf", wf) + hid("names_csv", ",".join(chosen)) + hid("preview_id", p["preview_id"]), csrf, button=x("w_save", lang)) + f'<p><a href="{e(L("/project/workbook", lang, pid=pid, wf=wf))}">{e(V.x("cancel", lang))}</a></p>')
        except DeltaRefusal as exc:
            out.append(f'<p class="flash" role="alert">{e(V.refusal(exc, lang))}</p>')
    tr = q1(q, "trace") or "MIN_MARGIN"
    t_ = WR.trace(desk, data, tr)
    out.append(f'<details><summary>{e(x("w_lineage", lang))}{_frtypo.colon(lang)} {e(tr)}</summary>' + (f'<p class="una">{e(x("w_bad_line", lang))} {e(json.dumps(t_["problems"], ensure_ascii=False))}</p>' if not t_["verified_lineage"] else f'<p>{e(x("w_ok_line", lang))}{_frtypo.colon(lang)} ' + ", ".join(e(f'{i["name"]}={i["value"]}') + (f' → {e(i["calendar_item"])}' if i["calendar_item"] else "") for i in t_["inputs"]) + "</p>") + "<ul class=c>" + "".join(f'<li>{e(c_["name"])} = {e(c_["formula"])}</li>' for c_ in t_["chain"]) + "</ul></details>")
    out.append("</section>")
    return "".join(out)


# ---------------------------------------------------------------- checkpoints
def compare_table(lang, c):
    rows = []
    for r in c["rows"][:60]:
        where = f'{r.get("schedule") or ""}{" / " + r["item"] if r.get("item") else ""}{(" . " + r["field"]) if r.get("field") else ""}'
        if r.get("source_a") or r.get("source_b"):                                # R03-22: the cited source version before and after
            where += f' [{", ".join(r.get("source_a") or ["—"])} → {", ".join(r.get("source_b") or ["—"])}]'
        rows.append([e(x("classes", lang)[r["class"]]), e(where), e(json.dumps(r.get("a"), ensure_ascii=False, default=str)), e(json.dumps(r.get("b"), ensure_ascii=False, default=str))])
    out = K.table(x("k_tbl", lang), [x("k_class", lang), x("k_where", lang), x("k_was", lang), x("k_now", lang)], rows, numeric_from=9)
    from v9.delta import fxdisclose as FXD
    out += "".join(FXD.compare_basis_html(r, lang) for r in c["rows"][:60])                  # R03-42 wa (R0341-FX-01): same calendar version, different stored readings
    fc = c.get("first_changed")
    if fc:
        out += f'<p>{e(x("k_first", lang))}{_frtypo.colon(lang)} {e((fc.get("from") or {}).get("id") or "—")} → {e((fc.get("to") or {}).get("id") or "—")}</p>'
    po = c.get("plans_only") or {}
    for side, lab in (("b", ("Plans présents seulement au second point de contrôle", "Plans only in the second checkpoint")), ("a", ("Plans présents seulement au premier point de contrôle", "Plans only in the first checkpoint"))):
        if po.get(side):                                                         # R0327-CKCMP-01: a plan added or removed between checkpoints is shown, never summarised as no change
            out += f'<p data-plans-only="{side}:{e(",".join(po[side]))}">{e(lab[0] if lang == "fr" else lab[1])}{" :" if lang == "fr" else ":"} {e(", ".join(po[side]))}</p>'
    if not c.get("financial_change") and not (po.get("a") or po.get("b")):
        out += f'<p class="mut">{e(x("k_no_fin", lang))}</p>'
    return out


def v_checkpoints(desk, lang, q, csrf, flash=None):
    rec = _rec(desk, q); pid = rec["id"]; cks = rec["body"].get("checkpoints") or []; out = []
    out.append(fm("/project/checkpoint/save", lang, hid("pid", pid) + f'<label>{e(x("k_note", lang))}<input name="note" style="width:100%"></label>', csrf, button=x("k_btn", lang)))
    if cks:
        out.append(f'<section><h2>{e(x("k_list", lang))}</h2><ul class=c>' + "".join(f'<li>{a("/project/checkpoint", lang, c["id"], pid=pid, ck=c["id"], ckr=c["rev"])} {e(c.get("note") or "")}</li>' for c in cks) + "</ul></section>")
        ff = rec["body"].get("forked_from") or {}                                   # R03-44 yi (order §19 journey I / §20): a branch is compared with the checkpoint it came from
        cho = [(c["id"], c["id"]) for c in cks] + ([(ff["checkpoint"], f'{ff["checkpoint"]} — ' + (f"point d’origine de cette branche ({ff.get('project')})" if lang == "fr" else f"origin of this branch ({ff.get('project')})"))]
                                                    if ff.get("checkpoint") and ff["checkpoint"] not in {c["id"] for c in cks} else [])
        opt = lambda n: f'<select name="{n}">' + "".join(f'<option value="{K.esc_exact(v_)}"{" selected" if (q1(q, n) == v_ or (n == "a" and not q1(q, "a") and v_ == ff.get("checkpoint"))) else ""}>{e(l_)}</option>' for v_, l_ in cho) + "</select>"
        out.append(fm("/project/compare", lang, hid("pid", pid) + f'<div class="grid"><label>{e(x("k_a", lang))}{opt("a")}</label><label>{e(x("k_b", lang))}{opt("b")}</label></div>', csrf, button=x("k_cmp_btn", lang), method="get"))
    else:
        out.append(f'<p>{e(x("k_none", lang))}</p>')
    out.append(V._back(lang, pid))
    return shell(lang, x("k_title", lang), "".join(out), q, flash=flash)


def v_checkpoint(desk, lang, q, csrf, flash=None):
    rec = _rec(desk, q); ck = R.ResearchStore(desk.root).get(q1(q, "ck"), int(q1(q, "ckr")) if q1(q, "ckr").isdecimal() else None); o_ = CK.open_(desk, ck); pid = rec["id"]
    out = [f'<p><b>{e(ck["body"]["question"])}</b> {V.badge(lang)}</p><p class="mut">{e(ck["body"].get("note") or "")}</p>', f'<section><h2>{e(x("k_pinned", lang))}</h2><ul class=c>' + "".join(f'<li>{e(V.lab("kinds", m["member"]["kind"], lang))} {e(m["member"]["id"])} v{e(m["member"].get("rev"))} — {e(st_(m["state"], lang))}</li>' for m in o_["members"]) + "</ul></section>"]
    res = ck["body"]["results"]
    if res:
        out.append(_stored_vs_now_html(desk, lang, pid, ck))                    # R03-42 wa (R0341-FX-01): stored value labelled as stored, vs the current computation
    if o_["unresolved"]:
        out.append(f'<section><h2>{e(x("k_unres", lang))}</h2><ul class=c>' + "".join(f"<li>{e(u)}</li>" for u in o_["unresolved"]) + "</ul></section>")
    out.append(fm("/project/fork", lang, hid("pid", pid) + hid("ck", ck["id"]) + hid("ckr", ck["revision"]) + f'<label>{e(x("k_fork_n", lang))}<input name="name" required></label>', csrf, button=x("k_fork_b", lang)))
    out.append(f'<p class="mut">{a("/project/fork", lang, "Prévisualiser ce qui sera copié, référencé ou refusé" if lang == "fr" else "Preview what the fork copies, references or refuses", pid=pid, ck=ck["id"], go="1")}</p>')
    out.append(f'<p>{a("/project/package", lang, x("k_pkg", lang), pid=pid, ck=ck["id"])} · '                     # R03-44 yi (journey I): the list holds the comparison form
               f'{a("/project/checkpoints", lang, "Points de contrôle et comparaison" if lang == "fr" else "Checkpoints and comparison", pid=pid)}</p>' + V._back(lang, pid))
    return shell(lang, f'{x("k_opened", lang)} {ck["id"]}', "".join(out), q, flash=flash)


def _stored_vs_now_html(desk, lang, pid, ck) -> str:
    """R03-42 wa (R0341-FX-01): each calendar result STORED in the checkpoint, labelled as stored (the checkpoint does not record which
    version computed it), next to the current computation of the same pinned version; for an undeclared from_per_to quotation, which
    reading the stored value equals. Reads only."""
    from v9.delta import fxdisclose as FXD
    st = R.ResearchStore(desk.root); rows = []
    for m in ck["body"]["members"]:
        if m["kind"] != "SCHEDULE" or m["id"] not in ck["body"]["results"]:
            continue
        try:
            body = st.get(m["id"], m.get("rev"))["body"]
        except DeltaRefusal:
            body = None
        v = ck["body"]["results"][m["id"]]
        c_, sc_ = FXD._colon(lang), ("\u00a0; " if lang == "fr" else "; ")
        detail = f'{FXD.reading(v, lang)}{sc_}{x("c_first", lang)}{c_}{(v.get("first_failure") or {}).get("date") or "—"}{sc_}{x("c_arith", lang)}{c_}{num(v.get("aggregate_end"), lang)}'
        rows.append(FXD.stored_html(m["id"], FXD.stored_vs_now(v, body), lang, href=L("/project/calendar", lang, pid=pid, sc=m["id"], rev=m.get("rev")), detail=detail))
        if body is not None:                                                     # R03-43 xc (WA-D4/WA-D5): the pinned calendar's input notes
            nh = FXD.input_notes_html(body, lang, name=m["id"])
            if nh:
                rows.append(f'<li data-input-notes="{e(m["id"])}">{nh}</li>')
    seen = {m["id"] for m in ck["body"]["members"] if m["kind"] == "SCHEDULE"}
    rows += [f'<li>{e(k)}: {e(st_(v.get("status"), lang))}</li>' for k, v in ck["body"]["results"].items() if k not in seen]
    return f'<section data-checkpoint-results="STORED_AND_NOW"><ul class=c>{"".join(rows)}</ul></section>' if rows else ""


CMP_PICK = {"en": "Choose two saved checkpoints of this project (First and Second), then compare them. Nothing was compared and nothing was saved.",
            "fr": "Choisissez deux points de contrôle enregistrés de ce projet (Premier et Second), puis comparez-les. Rien n’a été comparé et rien n’a été enregistré.",
            "go": {"en": "Open the checkpoints of this project", "fr": "Ouvrir les points de contrôle de ce projet"}}


def v_compare(desk, lang, q, csrf, flash=None):
    rec = _rec(desk, q)
    if not q1(q, "a") or not q1(q, "b"):                                           # R03-48 wj (R0348-WJ-CMP-01): opened without a choice it said
        L_ = "fr" if lang == "fr" else "en"                                         # "no draft research record" (an empty id): say what to choose instead
        return shell(lang, x("k_compare", lang), f'<p class="flash" role="status" data-compare-needs="CHOOSE_TWO">{e(CMP_PICK[L_])}</p><p><a href="{e(K.href("/project/checkpoints", lang, {"pid": rec["id"]}))}">{e(CMP_PICK["go"][L_])}</a></p>' + V._back(lang, rec["id"]), q, flash=flash)
    st = R.ResearchStore(desk.root); ca, cb = st.get(q1(q, "a")), st.get(q1(q, "b")); c = CK.compare(desk, ca, cb); pid = rec["id"]
    body = compare_table(lang, c) if (c["rows"] or (c.get("plans_only") or {}).get("a") or (c.get("plans_only") or {}).get("b")) else f'<p>{e(x("k_no_fin", lang))}</p>'
    from v9.delta import fxdisclose as FXD                                          # R03-43 xc (WA-D4/WA-D5): the input notes of every calendar compared, per side
    seen_ = set()
    for side in (ca, cb):
        for m in side["body"]["members"]:
            if m["kind"] != "SCHEDULE" or (m["id"], m.get("rev")) in seen_:
                continue
            seen_.add((m["id"], m.get("rev")))
            try:
                b_ = st.get(m["id"], m.get("rev"))["body"]
            except DeltaRefusal:
                continue
            body += FXD.input_notes_html(b_, lang, name=f'{m["id"]} v{m.get("rev")}')
    return shell(lang, x("k_compare", lang), body + V._back(lang, pid), q, flash=flash)


CTX_STATE = {"en": {"SOURCE_CHANGED": "the source changed after this was saved", "NOT_SUPPORTED": "not supported by the source", "STALE": "stale: a newer revision of the source context exists", "MISSING": "source context missing",
                    "CONFLICT": "conflicts with the source", "NO_DOCUMENT": "no document", "NO_CELL": "no cell", "AMBIGUOUS_CITATION": "ambiguous citation", "AMBIGUOUS_PASSAGE": "ambiguous passage", "NOT_CHECKED_LIMIT": "not checked (limit reached)",
                    "LISTED_OBLIGATIONS_COVERED_UNDER_UNSUPPORTED_ASSUMPTIONS": "listed obligations covered only under unsupported assumptions", "NONE_LISTED": "no obligation listed"},
             "fr": {"SOURCE_CHANGED": "la source a changé depuis l’enregistrement", "NOT_SUPPORTED": "non étayé par la source", "STALE": "périmé : une révision plus récente du contexte source existe", "MISSING": "contexte source manquant",
                    "CONFLICT": "en conflit avec la source", "NO_DOCUMENT": "aucun document", "NO_CELL": "aucune cellule", "AMBIGUOUS_CITATION": "citation ambiguë", "AMBIGUOUS_PASSAGE": "passage ambigu", "NOT_CHECKED_LIMIT": "non vérifié (limite atteinte)",
                    "LISTED_OBLIGATIONS_COVERED_UNDER_UNSUPPORTED_ASSUMPTIONS": "obligations listées couvertes seulement sous des hypothèses non étayées", "NONE_LISTED": "aucune obligation listée"}}


def package_source_status(lang, report):
    snapshot = (report.get("source_status_at_export") or {}).get("observation")
    heading = "État des sources lors de l’export" if lang == "fr" else "Source status at export"
    note = ("Observation de l’expéditeur à la date indiquée. Le rejeu historique ne vérifie pas les sources actuelles du destinataire. Les entrées sans citation ne prouvent aucun soutien documentaire."
            if lang == "fr" else "Exporter observation at the stated time. Historical replay does not verify the recipient’s current sources. Inputs without citations do not establish source support.")
    body = f'<section data-package-source-status="1"><h2>{e(heading)}</h2><p>{e(note)}</p>'
    if snapshot:
        body += f'<p>{e(snapshot["checked_at"])}</p><ul>'
        from v9.delta import financing_view as _FNV                              # R03-48 wj (R0348-WJ-PKG-01): codes in words (read-only table); codes kept in data-*
        vs = dict(_FNV.VSTATE["fr" if lang == "fr" else "en"], **CTX_STATE["fr" if lang == "fr" else "en"])
        for row in snapshot["rows"]:
            states = ", ".join(f'{c["item"]}{_frtypo.colon(lang)} {vs.get(c["state"], c["state"])}' for c in row["contexts"])
            body += f'<li data-claim="{e(row["claim"])}" data-states="{e(",".join(c["item"] + ":" + c["state"] for c in row["contexts"]))}">{e(row["plan"])} — {e(vs.get(row["claim"], row["claim"]))} — {e(states or ("Aucune citation" if lang == "fr" else "No citations"))}</li>'
        body += "</ul>"
    else:
        body += '<p data-source-status="NOT_RECORDED">' + ("Non consigné dans ce format." if lang == "fr" else "Not recorded in this format.") + "</p>"
    body += "</section>"
    return body


# R03-40 wc (order item 5): a blocked project is refused by name with what to do; a partial package only by explicit selection, said everywhere
PKG_X = {"en": {"h": "This project cannot be packaged complete", "nothing": "Nothing was exported or saved.", "rec": "Record", "state": "Why it blocks the package", "sel": "Exclude",
                "fix": "Correct the record: for a calendar refused for precision, enter the amounts and rates so that every amount has a terminating decimal (for example the rate quoted the other way round, if the source quotes it so). YUCLAW never rounds an amount to make a package.",
                "opt": "Or select each blocking record below to prepare a PARTIAL package. The package then says it is partial and lists every excluded record with its reason; the recipient sees the same list, and nothing is calculated from an excluded record.",
                "btn": "Prepare a partial package without the selected records", "ck": "A checkpoint package cannot leave records out: correct the record, or package the project itself.",
                "ph": "Partial package — not complete", "plead": "You chose to leave these records out because they cannot be packaged. The package says so in its manifest; the recipient sees this same list. The check below covers the carried records only.",
                "REFUSED": "its result is refused", "UNSUPPORTED_VERSION": "saved by a later version of YUCLAW", "ABSENT": "not in this workspace", "DEPENDS_ON_BLOCKED": "uses a record that cannot be packaged", "carried": "carried records only"},
         "fr": {"h": "Ce projet ne peut pas être mis en dossier complet", "nothing": "Rien n’a été exporté ni enregistré.", "rec": "Enregistrement", "state": "Pourquoi il bloque le dossier", "sel": "Exclure",
                "fix": "Corrigez l’enregistrement : pour un calendrier refusé pour précision, saisissez les montants et les taux de sorte que chaque montant ait une décimale finie (par exemple le taux coté dans l’autre sens, si la source le cote ainsi). YUCLAW n’arrondit jamais un montant pour faire un dossier.",
                "opt": "Ou sélectionnez ci-dessous chaque enregistrement bloquant pour préparer un dossier PARTIEL. Le dossier indique alors qu’il est partiel et liste chaque enregistrement exclu avec sa raison ; le destinataire voit la même liste, et rien n’est calculé à partir d’un enregistrement exclu.",
                "btn": "Préparer un dossier partiel sans les enregistrements sélectionnés", "ck": "Un dossier de point de contrôle ne peut pas exclure d’enregistrement : corrigez l’enregistrement, ou mettez le projet lui-même en dossier.",
                "ph": "Dossier partiel — incomplet", "plead": "Vous avez choisi d’exclure ces enregistrements parce qu’ils ne peuvent pas être mis en dossier. Le manifeste du dossier l’indique ; le destinataire voit cette même liste. La vérification ci-dessous ne porte que sur les enregistrements transmis.",
                "REFUSED": "son résultat est refusé", "UNSUPPORTED_VERSION": "enregistré par une version plus récente de YUCLAW", "ABSENT": "absent de cet espace", "DEPENDS_ON_BLOCKED": "utilise un enregistrement qui ne peut pas être mis en dossier", "carried": "enregistrements transmis seulement"}}


def _pkg_rec_link(lang, pid, b):
    if b["kind"] == "SCHEDULE" and b["state"] != "ABSENT":
        return a("/project/calendar", lang, f'{b["id"]}@{b["revision"]}', pid=pid, sc=b["id"], rev=b["revision"])
    return e(f'{b["id"]}@{b["revision"]}')


def exclusion_rows(lang, rows, pid=None) -> list:
    """One row per blocking or excluded record: the record (link where it has a page), its name, why, and the engine's code in the page's language."""
    L_ = "fr" if lang == "fr" else "en"
    return [[(_pkg_rec_link(lang, pid, b) if pid else e(f'{b["id"]}@{b["revision"]}')) + f'<br><span class="mut">{e(b.get("kind") or "")} · {e(b.get("name") or "")}</span>',
             f'<span data-exclusion-state="{e(b["state"])}">{e(PKG_X[L_].get(b["state"], b["state"]))}</span> — {e(K.reason_text(b.get("reason") or b.get("code") or "", lang))} <span class="mut">[{e(b.get("code") or "")}]</span>'] for b in rows]


def _package_blocked(desk, lang, q, rec, ck, exc):
    L_ = "fr" if lang == "fr" else "en"; pid = rec["id"]; bl = PP.blockers(desk, rec, ck)
    body = (f'<section data-package-blocked="{len(bl)}"><h2>{e(PKG_X[L_]["h"])}</h2>' + K.refusal_html(exc, lang) + f'<p data-saved="NOTHING">{e(PKG_X[L_]["nothing"])}</p>'
            + K.table(PKG_X[L_]["h"], [PKG_X[L_]["rec"], PKG_X[L_]["state"]], exclusion_rows(lang, bl, pid), numeric_from=9) + f'<p data-next-action="PACKAGE_BLOCKED">{e(PKG_X[L_]["fix"])}</p>')
    if ck is None and bl:
        boxes = "".join(f'<label><input type="checkbox" name="exclude" value="{K.esc_exact(_ref(b))}"> {e(PKG_X[L_]["sel"])} {e(_ref(b))}</label><br>' for b in bl)
        body += f'<p>{e(PKG_X[L_]["opt"])}</p>' + fm("/project/package", lang, hid("pid", pid) + boxes, None, button=PKG_X[L_]["btn"], method="get")
    elif ck is not None:
        body += f'<p>{e(PKG_X[L_]["ck"])}</p>'
    page = shell(lang, x("g_title", lang), body + "</section>" + V._back(lang, pid), q)
    out = K.RefusedPage(page.encode("utf-8") if isinstance(page, str) else page); out.status = 409
    return out


def _ref(b) -> str:
    return f'{b["id"]}@{b["revision"]}'


PKG_SCOPE = {"en": {"plans_h": "Not carried by this package: funding plans and financing alternatives",
                     "plans": "This package format does not carry the project’s funding plans or financing alternatives, so the recipient cannot replay them from it: {items}. The arithmetic check below covers the project records this package carries only.",
                     "plans_next": "To send the plans as well, download the project package (not a checkpoint package): it carries each plan version and the recipient replays it.", "proj": "Open the project package",
                     "unsigned": "Unsigned: the hashes inside show that the package is consistent with itself. They do not show who made it or what they intended, and a digest alone does not prove the sender’s identity."},
             "fr": {"plans_h": "Non transmis par ce dossier : plans de financement et solutions de financement",
                     "plans": "Ce format de dossier ne transmet ni les plans de financement ni les solutions de financement du projet ; le destinataire ne peut donc pas les rejouer à partir de ce dossier : {items}. La vérification arithmétique ci-dessous ne porte que sur les enregistrements du projet transmis par ce dossier.",
                     "plans_next": "Pour envoyer aussi les plans, téléchargez le dossier du projet (et non un dossier de point de contrôle) : il transmet chaque version de plan, que le destinataire rejoue.", "proj": "Ouvrir le dossier du projet",
                     "unsigned": "Non signé : les empreintes contenues montrent que le dossier est cohérent avec lui-même. Elles ne montrent ni qui l’a fait ni dans quelle intention, et une empreinte seule ne prouve pas l’identité de l’expéditeur."}}


def package_scope_html(desk, lang, pid, ck, v2, *, schema=None) -> str:
    """R03-44 yi (order §21): before the customer downloads a package, say (a) which of the project's funding plans and financing
    alternatives the chosen format cannot carry (verify3 reports plans / financing NOT_IN_THIS_PACKAGE_FORMAT), with the way to send them,
    and (b) that the package is unsigned and a digest is not the sender's identity. Reads only; the package bytes are unchanged."""
    T_ = PKG_SCOPE["fr" if lang == "fr" else "en"]; out = f'<p class="mut" data-package-authenticity="UNSIGNED">{e(T_["unsigned"])}</p>'
    v1 = schema not in (PP.SCHEMA2, PP.SCHEMA3)                                    # the /1 format carries neither plans nor financing alternatives
    plans_nf = v1 or ((v2 or {}).get("plans") or {}).get("state") == "NOT_IN_THIS_PACKAGE_FORMAT"
    fin_nf = v1 or ((v2 or {}).get("arithmetic") or {}).get("financing") == "NOT_IN_THIS_PACKAGE_FORMAT"
    st = R.ResearchStore(desk.root); left = []
    for kind, flag in (("FUNDING_PLAN", plans_nf), ("FINANCING", fin_nf)):
        if flag:
            left += [f'{r_["id"]} v{r_["revision"]}' for r_ in st.current(kind) if (r_.get("body") or {}).get("project") == pid]
    if left:
        out = (f'<section data-package-plans="NOT_IN_THIS_PACKAGE_FORMAT" data-package-not-carried="{e(",".join(left))}"><h2>{e(T_["plans_h"])}</h2>'
               f'<p>{e(T_["plans"].format(items=", ".join(left)))}</p>'
               + (f'<p data-next-action="PACKAGE_PLANS_NOT_CARRIED">{e(T_["plans_next"])} {a("/project/package", lang, T_["proj"], pid=pid)}</p>' if ck is not None else "") + "</section>" + out)
    return out


def v_package(desk, lang, q, csrf, flash=None):
    rec = _rec(desk, q); pid = rec["id"]; ck = R.ResearchStore(desk.root).get(q1(q, "ck")) if q1(q, "ck") else None
    excl = [x_ for x_ in (q.get("exclude") or []) if x_]
    try:
        if ck is None:
            data = PP.export3(desk, rec, ck, exclude=excl or None)                      # R03-15: /3 with funding plans, citation contexts or fork lineage; /2 with financing; else /1
        else:
            if excl:
                raise DeltaRefusal("PACKAGE_EXCLUSION_NOT_NEEDED", "a checkpoint package cannot leave records out; nothing was exported")
            data = PP.export_checkpoint(desk, rec, ck)                                    # R03-41 wa: the /1 format cannot declare the quotation; such a checkpoint
            #                                                                               travels as /3, declared (R03-42 wb: one rule shared with the CLI)
    except DeltaRefusal as exc:
        if exc.code == "PACKAGE_BLOCKED":
            return _package_blocked(desk, lang, q, rec, ck, exc)
        raise
    if q1(q, "download") == "1":
        return ("bytes", data, "application/zip", f"{pid}_package.zip" if not excl else f"{pid}_package_PARTIAL.zip")
    v2 = {}
    if PP.open_package3(data)[2] in (PP.SCHEMA2, PP.SCHEMA3):
        v2 = PP.verify3(data); v = {"status": "REPRODUCED" if v2["arithmetic"]["state"] == "REPRODUCED" and (v2.get("plans") or {}).get("state") in (None, "NONE", "REPRODUCED", "NOT_IN_THIS_PACKAGE_FORMAT") else "NOT_REPRODUCED"}; s_ = {"rows": [{"id": r_["id"]} for r_ in v2["typed_context"]["rows"]], "attached_bytes": 0, "requirements": v2["source_bytes"]["requirements"], "coverage": v2["source_bytes"]["state"]}
    else:
        v = PP.verify(data); s_ = PP.sources(data)
    rs = "".join(f'<li>{e(r["id"].split(":")[0][:16])}…</li>' for r in s_["rows"])
    L_ = "fr" if lang == "fr" else "en"; part = (v2.get("completeness") or {}).get("excluded") or []
    psec = (f'<section data-package-completeness="PARTIAL"><h2>{e(PKG_X[L_]["ph"])}</h2><p>{e(PKG_X[L_]["plead"])}</p>' + K.table(PKG_X[L_]["ph"], [PKG_X[L_]["rec"], PKG_X[L_]["state"]], exclusion_rows(lang, part, pid), numeric_from=9) + "</section>") if part else ""
    body = psec + f'<p>{e(x("g_lead", lang))}</p><p>{a("/project/package", lang, x("g_dl", lang), pid=pid, ck=(ck or {}).get("id"), download="1", exclude=",".join(PP.f_ref(k) for k in PP.parse_exclusions(excl)) if excl else None)}</p><section><h2>{e(x("g_check", lang))}</h2><p>{e(x("g_arith", lang))}{_frtypo.colon(lang)} <b>{e(x("g_repro" if v["status"] == "REPRODUCED" else "g_notrepro", lang))}</b>{e(" (" + PKG_X[L_]["carried"] + ")") if part else ""} {V.badge(lang, "arith") if v["status"] == "REPRODUCED" else ""}</p><p>{e(x("g_src", lang))}{_frtypo.colon(lang)} {e(x("g_cov", lang).format(a=s_["attached_bytes"], n=s_["requirements"], c=st_(s_["coverage"], lang)))}</p></section>' + (f'<section><h2>{e(x("g_need", lang))}</h2><ul class=c>{rs}</ul></section>' if s_["rows"] else f'<p>{e(x("g_none", lang))}</p>') + V._back(lang, pid)
    body += package_source_status(lang, v2)
    body = package_scope_html(desk, lang, pid, ck, v2, schema=PP.open_package3(data)[2]) + body                     # R03-44 yi (order §21): what this package cannot replay, and that it is unsigned, BEFORE download
    from v9.delta import fxdisclose as FXD
    body = FXD.package_html((v2 or v).get("quotation_not_declared") or [], lang) + body       # R03-42 wa (R0341-FX-01): what the recipient will see
    body = FXD.input_notes_package_html((v2 or v).get("input_notes") or [], {k_: b_ for k_, b_, _n in _input_noted(desk, rec)}, lang) + body   # R03-43 xc (WA-D4/WA-D5)
    return shell(lang, x("g_title", lang), body, q, flash=flash)


# ---------------------------------------------------------------- R8 report, R6 export, R3 search, R5 templates
def report(desk, rec) -> dict:
    """Missing artifacts apart from untested behavior. Coverage counts references, not correctness; nothing here is a score."""
    ms = rec["body"]["members"]; states = {f'{m["kind"]}:{m["id"]}': P.member_state(desk, m) for m in ms}; replay = []; need = []; broken = []
    for m in ms:
        st = states[f'{m["kind"]}:{m["id"]}']
        if st["state"] != "OK":
            broken.append({"kind": m["kind"], "id": m["id"], "reason": st.get("reason"), "route": "/project"}); continue
        if m["kind"] in ("SCHEDULE", "BRIDGE", "FRONTIER", "WORKPLAN", "RECON"):
            replay.append({"kind": m["kind"], "id": m["id"], "route": {"SCHEDULE": "/project/calendar", "BRIDGE": "/project/bridge", "FRONTIER": "/project/explore", "WORKPLAN": "/project/plan", "RECON": "/project/recon"}[m["kind"]]})
    for r in P.shelf_rows(desk, rec):
        if r["state"] != "OK":
            need.append({"oid": r["oid"], "state": r["state"], "route": "/project/sources"})
    q = CF.build(desk, rec); conflicts = [{"key": i["key"], "kind": i["kind"], "route": "/project/conflicts"} for i in q["items"] if i["kind"] in ("CONFLICT", "AMBIGUOUS_CONVENTION")]
    return {"members": len(ms), "present": len(ms) - len(broken), "replayable": replay, "needs_document": need, "conflicts": conflicts, "broken": broken, "owner_decisions_recorded": 0, "note": "coverage is a count of what is present; not an accuracy measure"}


def _rsv_section(desk, lang, rec):
    from v9.delta import riskscan_view as RSV                                     # R03-43 xr: a labelled computed section; nothing is stored
    try:
        return RSV.report_section(desk, lang, rec)
    except Exception:                                                              # noqa: BLE001 -- the report never fails because of a derived section
        return ""


def v_report(desk, lang, q, csrf, flash=None):
    rec = _rec(desk, q); pid = rec["id"]; r = report(desk, rec); li = lambda it, tx: "".join(f'<li>{e(tx(i))} {a(i["route"], lang, x("h_go", lang), pid=pid)}</li>' for i in it)
    body = f'<p>{e(x("h_lead", lang))}</p><p>{e(x("h_cov", lang).format(a=r["present"], n=r["members"]))}</p>' + "".join(f'<section><h2>{e(x(h, lang))}</h2><ul class=c>{li(its, fn) or "<li>—</li>"}</ul></section>' for h, its, fn in (("h_replay", r["replayable"], lambda i: f'{V.lab("kinds", i["kind"], lang)} {i["id"]}'), ("h_need", r["needs_document"], lambda i: f'{i["oid"][:16]}… {i["state"]}'), ("h_conf", r["conflicts"], lambda i: f'{i["key"]}: {x("q_kinds", lang).get(i["kind"], i["kind"])}'), ("h_omit", r["broken"], lambda i: f'{i["kind"]} {i["id"]}: {i.get("reason")}'))) + f'<section><h2>{e(x("h_owner", lang))}</h2><p>{e(x("h_owner_txt", lang))}</p></section>' + _rsv_section(desk, lang, rec) + V._back(lang, pid)
    return shell(lang, x("h_title", lang), body, q, flash=flash)


EXPORT_COLS = ["record", "kind", "item", "event_date", "available_at", "entity", "metric", "unit", "currency", "value", "transformation", "draft_state", "source_pin"]


def export_rows(desk, rec) -> list:
    rows = []; st = R.ResearchStore(desk.root)
    for m in rec["body"]["members"]:
        if m["kind"] == "SCHEDULE":
            r = st.get(m["id"], m.get("rev")); ccy = r["body"]["currency"]
            try:                                                                  # R0338-IR-03: expanded under the calendar's own contract, as the calendar page runs it
                evs = PC.expand(V.PC_cal(r))["events"]
            except DeltaRefusal as exc:
                if exc.code != "CALC_PRECISION":                                  # R03-43 xc (WA-D6): e.g. a quotation word this build does not declare: the calendar
                    rows.append({"record": f'{r["id"]}@{r["revision"]}', "kind": "calendar", "item": "", "event_date": "", "available_at": "", "entity": "",   # is named as
                                 "metric": f"no value exported: this version refuses this calendar ({exc.code})", "unit": r["body"].get("unit"), "currency": ccy, "value": "",  # refused; the
                                 "transformation": f"{exc.code}_REFUSED", "draft_state": "REFUSED", "source_pin": ""})       # rest of the project is still exported
                    continue
                rows.append({"record": f'{r["id"]}@{r["revision"]}', "kind": "calendar", "item": "", "event_date": "", "available_at": "", "entity": "", "metric": "no value exported: an amount (e.g. a currency conversion) has no terminating decimal and the exact calendar contract rounds nothing",
                             "unit": r["body"]["unit"], "currency": ccy, "value": "", "transformation": "CALC_PRECISION_REFUSED", "draft_state": "REFUSED", "source_pin": ""})
                continue
            und = set(PC.undeclared_quotation(V.PC_cal(r)))                         # R03-42 wa (R0341-FX-01): a value read under an undeclared quotation says so
            from v9.delta import fxdisclose as FXD
            tok = FXD.input_note_tokens(r["body"])                                    # R03-43 xc (WA-D4/WA-D5): the item's input note follows its value
            for ev in evs:
                tr = ";".join(t_ for t_ in ("ASSUMED_RECURRENCE" if ev.get("assumed_recurrence") else "", "FX_QUOTATION_NOT_DECLARED_BY_FORMAT" if (ev.get("instance_of") or ev["id"]) in und else "", *tok.get(ev.get("instance_of") or ev["id"], ())) if t_)
                rows.append({"record": f'{r["id"]}@{r["revision"]}', "kind": ev["kind"], "item": ev["id"], "event_date": ev.get("date") or "", "available_at": "", "entity": "", "metric": ev.get("label") or "", "unit": r["body"]["unit"], "currency": ccy, "value": str(ev["amount"]), "transformation": tr, "draft_state": ev.get("status") or "", "source_pin": json.dumps(ev.get("source"), sort_keys=True) if ev.get("source") else ""})
        if m["kind"] == "BRIDGE":
            r = st.get(m["id"], m.get("rev")); res = r["body"]["result"]["result"]; o = res
            rows.append({"record": f'{r["id"]}@{r["revision"]}', "kind": "derivation", "item": r["body"]["op"], "event_date": (res["period"] or {}).get("end") or "", "available_at": r["body"]["availability"].get("date") or "", "entity": o.get("entity") or "", "metric": o.get("metric") or "", "unit": o.get("unit") or "", "currency": o.get("currency") or "", "value": str(o["normalized"]), "transformation": r["body"]["op"], "draft_state": "DRAFT", "source_pin": json.dumps(sorted(i["oid"] for i in r["body"]["inputs"]))})
    return rows


def to_csv_rows(rows: list) -> bytes:
    b = io.StringIO(); w_ = csv.writer(b); w_.writerow(EXPORT_COLS)
    for r in rows:
        w_.writerow([WP.neutralize(r[c]) if c != "value" or not re.fullmatch(r"-?[0-9]+(\.[0-9]+)?", str(r[c] or ""), re.ASCII) else r[c] for c in EXPORT_COLS])
    return b.getvalue().encode("utf-8")


def read_csv_rows(data: bytes) -> list:
    return list(_ISO.csv_dicts(data.decode("utf-8")))


def _input_noted(desk, rec) -> list:
    """R03-43 xc (WA-D4/WA-D5): (id@rev, body, name) of the project's calendars with a read-time input note (item unit not used; two effective
    rates for one currency and rate date)."""
    from v9.delta import fxdisclose as FXD
    st = R.ResearchStore(desk.root); out = []
    for m in rec["body"]["members"]:
        if m["kind"] == "SCHEDULE":
            try:
                r = st.get(m["id"], m.get("rev")); n = FXD.input_notes(r["body"])
            except Exception:                                                      # noqa: BLE001 — a note never stops a page
                continue
            if any(n.values()):
                out.append((f'{r["id"]}@{r["revision"]}', r["body"], r["name"]))
    return out


def _quotation_not_declared(desk, rec) -> list:
    """R03-42 wa (R0341-FX-01): (id@rev, body, name) of the project's calendars whose format leaves a stated from_per_to quotation undeclared."""
    st = R.ResearchStore(desk.root); out = []
    for m in rec["body"]["members"]:
        if m["kind"] == "SCHEDULE":
            try:
                r = st.get(m["id"], m.get("rev"))
            except DeltaRefusal:
                continue
            if PC.undeclared_quotation(V.PC_cal(r)):
                out.append((f'{r["id"]}@{r["revision"]}', r["body"], r["name"]))
    return out


def v_export(desk, lang, q, csrf, flash=None):
    rec = _rec(desk, q); pid = rec["id"]; rows = export_rows(desk, rec); f_ = q1(q, "fmt")
    if f_ == "csv":
        return ("bytes", to_csv_rows(rows), "text/csv; charset=utf-8", f"{pid}_events.csv")
    from v9.delta import fxdisclose as FXD
    qnd = _quotation_not_declared(desk, rec)                                            # R03-42 wa (R0341-FX-01)
    notes = _input_noted(desk, rec)                                                     # R03-43 xc (WA-D4/WA-D5)
    if f_ == "json":
        return ("bytes", (json.dumps({"project": pid, "rows": rows, "note": "values are machine-readable strings; not localized"} | ({"quotation_not_declared": [dict(FXD.summary(b_), record=k_) for k_, b_, _n in qnd]} if qnd else {}) | ({"input_notes": FXD.input_notes_report([dict(kind="SCHEDULE", id=k_.split("@")[0], revision=k_.split("@")[1], body=b_) for k_, b_, _n in notes])} if notes else {}), indent=1, ensure_ascii=False) + "\n").encode("utf-8"), "application/json", f"{pid}_events.json")
    other = [(r_["record"], r_["transformation"][:-len("_REFUSED")]) for r_ in rows if r_["draft_state"] == "REFUSED" and r_["transformation"] not in ("CALC_PRECISION_REFUSED",) and r_["transformation"].endswith("_REFUSED")]
    refused = [r_["record"] for r_ in rows if r_["transformation"] == "CALC_PRECISION_REFUSED"]           # R0338-IR-03: said on the page, in the page's language
    note = (f'<p class="flash" role="alert" data-export-refused="CALC_PRECISION">{e(", ".join(refused))}: {e(V.refusal(DeltaRefusal("CALC_PRECISION", "an amount in this calculation (e.g. a coupon or a currency conversion) has no terminating decimal; under the exact calendar contract nothing is rounded, so no value is exported"), lang))}</p>' if refused else "")
    note += "".join(FXD.note_html(b_, lang, name=n_, href=L("/project/calendar", lang, pid=pid, sc=k_.split("@")[0], rev=k_.split("@")[1])) for k_, b_, n_ in qnd)
    note += "".join(FXD.input_notes_html(b_, lang, name=n_) for k_, b_, n_ in notes if k_ not in {k for k, _b, _n in qnd})     # note_html already carries them for qnd
    note += "".join(f'<p class="flash" role="alert" data-export-refused="{e(c_)}">{e(k_)}{":" if lang != "fr" else chr(0xa0) + ":"} {e(V.refusal(DeltaRefusal(c_, "no value exported"), lang))}</p>' for k_, c_ in other)   # R03-43 xc (WA-D6)
    return shell(lang, x("x_title", lang), note + f'<p>{e(x("x_lead", lang))}</p><p>{a("/project/export", lang, x("x_csv", lang), pid=pid, fmt="csv")} · {a("/project/export", lang, x("x_json", lang), pid=pid, fmt="json")}</p><p class="mut">{len(rows)} rows</p>' + V._back(lang, pid), q, flash=flash)


MAX_SEARCH_DOCS, MAX_SEARCH_BYTES, MAX_HITS = 20, 8_000_000, 30


def search(desk, docs: dict, term: str) -> list:
    """R3: within this project's documents only: not the home directory, not the web. A hit is a suggested location."""
    out = []
    term = term.strip()
    if len(term) < 3:
        return out
    for sha, d in list(sorted(docs.items()))[:MAX_SEARCH_DOCS]:
        o = SI.open_verified(desk.root, sha)
        if not o or o.get("raw") is None:
            out.append({"sha": sha, "url": d.get("url"), "state": "MISSING_ORIGINAL", "hits": 0}); continue
        if len(o["raw"]) > MAX_SEARCH_BYTES:
            out.append({"sha": sha, "url": d.get("url"), "state": "FILE_TOO_LARGE", "hits": 0}); continue
        view = SV.text_view_for(o["raw"], desk); txt = view.get("text") or ""; n = txt.count(term)
        if n:
            out.append({"sha": sha, "url": d.get("url"), "state": "DUPLICATE_PHRASE" if n > 1 else "FOUND", "hits": n, "derivative": view.get("kind") or view.get("parser"), "excerpt": txt[max(0, txt.find(term) - 40):txt.find(term) + 80]})
        if len(out) >= MAX_HITS:
            break
    return out


def search_section(desk, lang, rec, q, docs):
    term = q1(q, "qs"); body = fm("/project/sources", lang, hid("pid", rec["id"]) + f'<label>{e(x("search_q", lang))}<input name="qs" value="{K.esc_exact(term)}"></label>', "", button=x("search_btn", lang), method="prg"); res = ""
    if term:
        hits = search(desk, docs, term)
        res = "<ul class=c>" + "".join(f'<li>{e(x("s_hits", lang).format(n=h["hits"]) if h["hits"] else x("s_missing", lang))}: {e((h.get("url") or h["sha"])[-50:])}' + (f' {SV.open_html(lang, x("s_open", lang), h.get("url"), term, sha=h["sha"])}' if h["hits"] else "") + (f' <span class="tag">{e(x("s_dup", lang))}</span>' if h["state"] == "DUPLICATE_PHRASE" else "") + "</li>" for h in hits) + "</ul>" if hits else f'<p>{e(x("search_none", lang))}</p>'
    return f'<section><h2>{e(x("search", lang))}</h2><p class="mut">{e(x("search_note", lang))}</p>{body}{res}</section>'


TEMPLATE_KEYS = {"schema", "prompts", "source_needs", "task_fields"}
FORBIDDEN_IN_TEMPLATE = ("amount", "value", "values", "opening", "threshold", "source", "sha", "sha256", "fact", "facts", "approval", "approved", "decision", "accepted", "members", "shelf")


def clean_template(body: dict) -> tuple:
    """R5: only structure and prompts survive. Anything that looks like a source value or authority is removed and reported, before a draft can be created."""
    removed = []; out = {}
    for k, v in (body or {}).items():
        if k not in TEMPLATE_KEYS:
            removed.append(k); continue
        out[k] = v
    def scrub(v, p):
        if isinstance(v, dict):
            r2 = {}
            for k, w_ in v.items():
                if k.lower() in FORBIDDEN_IN_TEMPLATE:
                    removed.append(f"{p}.{k}"); continue
                r2[k] = scrub(w_, f"{p}.{k}")
            return r2
        if isinstance(v, list):
            return [scrub(i, f"{p}[{n}]") for n, i in enumerate(v)]
        return R.clean_text(v, 400) if isinstance(v, str) else None
    return {"schema": "yuclaw.project-template/1", **{k: scrub(v, k) for k, v in out.items() if k != "schema"}}, removed


def import_template(desk, text: str, name: str) -> dict:
    """R5: a template brought in from elsewhere. Fields that carry source values or authority are refused, and listed, before any draft exists."""
    try:
        body = json.loads(text)
    except ValueError as exc:
        raise DeltaRefusal("TEMPLATE_INPUT", f"not valid JSON: {exc}") from None
    if not isinstance(body, dict):
        raise DeltaRefusal("TEMPLATE_INPUT", "a template must be a JSON object")
    cleaned, removed = clean_template(body); bad = R.authority_fields(body)
    if removed or bad:
        raise DeltaRefusal("TEMPLATE_REFUSED", "this template carries fields it may not carry, and nothing was saved: " + ", ".join(sorted(set(removed) | set(bad))))
    return R.ResearchStore(desk.root).save("TEMPLATE", cleaned, name=R.clean_text(name, 160) or "Imported template")


def template_from(rec) -> dict:
    return clean_template({"prompts": [a_["text"] for a_ in rec["body"]["actions"]], "source_needs": [m["label"] for m in rec["body"]["members"] if m["kind"] == "SOURCE_REQUEST"], "task_fields": []})[0]


# ---------------------------------------------------------------- POST
def _redirect(path, lang, **p):
    return ("redirect", L(path, lang, **p))


def _ent(form):
    return {k: form.get(k, "") for k in ("entity", "metric", "measure", "basis") if form.get(k)}


def post(desk, path, form, multi, lang, csrf):
    """One entry for all project writes. A refusal re-renders the page the user came from, with their selection, and says what stayed unchanged."""
    from v9.delta import project_view as PV
    if path.startswith("/project/funding"):                                                      # R03-15: funding plans
        from v9.delta import funding_view as FU
        return FU.post(desk, path, form, multi, lang, csrf)
    if path.startswith("/project/wbfund/"):                                                      # R03-16: controlled funding-plan workbook (drafts only)
        from v9.delta import wbfund_view as WF
        return WF.post(desk, path, form, multi, lang, csrf)
    if path.startswith("/project/etfcmp/"):                                                      # R03-26 W01: two dated ETF returns (drafts only)
        from v9.delta import etfcmp_view as EC
        return EC.post(desk, path, form, multi, lang, csrf)
    if path.startswith("/project/events/"):                                                      # R03-37 W04: dated events and listing lines (drafts only)
        from v9.delta import events_view as EVN
        return EVN.post(desk, path, form, multi, lang, csrf)
    if path.startswith("/project/holdings/"):                                                    # R03-26 W02: a dated holdings snapshot from a pinned document (drafts only)
        from v9.delta import holdings_view as HV
        return HV.post(desk, path, form, multi, lang, csrf)
    if path.startswith("/project/etf/"):                                                         # R03-16: company links to dated ETF relationships (drafts only)
        from v9.delta import etf_view as EV
        return EV.post(desk, path, form, multi, lang, csrf)
    if path.startswith(("/project/revisions/", "/project/sensitivity/")):                       # R03-16: source revisions and bounded sensitivity (drafts only)
        from v9.delta import revision_view as RV
        return RV.post(desk, path, form, multi, lang, csrf)
    if path.startswith("/project/fork/"):                                                        # R03-15: complete forks (the R03-13 POST /project/fork stays below)
        from v9.delta import fork_view as FK
        return FK.post(desk, path, form, multi, lang, csrf)
    if path == "/project/cite/save":                                                             # R03-25: a citation proposed from an archived cell (drafts only)
        from v9.delta import cite_view as CI
        return CI.post(desk, form, lang, csrf)
    if path.startswith(("/project/financing", "/project/context", "/project/support")):          # R03-14: financing drafts
        from v9.delta import financing_view as FV
        return FV.post(desk, path, form, multi, lang, csrf)
    def back(view, flash, refusal_code=None, **extra):
        q = {k: [v] for k, v in form.items() if k not in ("csrf",)}; q.update({k: [v] if isinstance(v, str) else v for k, v in extra.items()})
        page = view(desk, lang, q, csrf, flash=flash)
        return ("html", 409, _with_refusal_code(page, refusal_code) if refusal_code else page)
    try:
        if path == "/projects/create":
            tpl = form.get("template"); actions = []; notes = ""
            if tpl:
                t_ = R.ResearchStore(desk.root).get(tpl); cleaned, removed = clean_template(t_["body"]); actions = [{"id": f"a{i + 1}", "text": str(p_), "done": False} for i, p_ in enumerate(cleaned.get("prompts") or [])]; notes = ("Named source needs: " + "; ".join(map(str, cleaned.get("source_needs") or []))) if cleaned.get("source_needs") else ""
            r = P.create(desk, name=form.get("name", ""), question=form.get("question", ""), cutoff=form.get("cutoff", ""), actions=actions, notes=notes); return _redirect("/project", lang, pid=r["id"])
        if path == "/projects/template/import":
            import_template(desk, form.get("template_json", ""), form.get("name", "")); return _redirect("/projects", lang)
        if path == "/projects/template/save":
            rec = P.get(desk, form["pid"]); r = R.ResearchStore(desk.root).save("TEMPLATE", template_from(rec), name=form.get("name") or rec["name"]); return _redirect("/project", lang, pid=form["pid"])
        rec = P.get(desk, form["pid"])
        if path == "/project/request/save":                                                  # R03-19 W03: next-source request from the served UI (a research request, not a fetch)
            from v9.delta import context_view as CXV, requests_view as RQ
            if form.get("source_class") not in CXV.SOURCE_CLASSES:
                raise DeltaRefusal("SOURCE_REQUEST", "choose one of the listed kinds of source")
            r_ = RQ.save_request(desk, entity=(form.get("entity") or "").strip(), metric=(form.get("metric") or "").strip(), period=(form.get("period") or "").strip(),
                                 source_class=form["source_class"], question_id=form.get("question_id") or None, thesis_id=form.get("thesis_id") or None)
            P.add_member(desk, rec, {"kind": "SOURCE_REQUEST", "id": r_["id"], "rev": r_.get("revision", 1), "label": f'{r_["body"]["metric"]} — {r_["body"]["period"]}'}); return _redirect("/project", lang, pid=rec["id"])
        if path == "/project/member/add":
            P.add_member(desk, rec, {"kind": form.get("kind"), "id": form.get("id", "").strip(), "rev": int(form["rev"]) if form.get("rev", "").isdecimal() else None, "label": form.get("label") or form.get("id")}); return _redirect("/project", lang, pid=rec["id"])
        if path == "/project/member/remove":
            P.remove_member(desk, rec, form["kind"], form["id"], int(form["rev"]) if form.get("rev", "").isdecimal() else None); return _redirect("/project", lang, pid=rec["id"])
        if path == "/project/action":
            P.actions_edit(desk, rec, add=form.get("add", ""), done=form.get("done", ""), up=form.get("up", ""), remove=form.get("remove", "")); return _redirect("/project", lang, pid=rec["id"])
        if path == "/project/obs/add":
            cells = [c for c in multi.get("c", []) if c]
            if not cells:
                raise DeltaRefusal("OBSERVATION_ID", "choose at least one cell; nothing was added")
            r = rec
            for c in cells:
                r = P.shelf_add(desk, r, c, overrides=_ent(form))
            return _redirect("/project/sources", lang, pid=rec["id"])
        if path == "/project/obs/remove":
            P.shelf_remove(desk, rec, form["oid"]); return _redirect("/project/sources", lang, pid=rec["id"])
        if path == "/project/recon/save":
            sel = form.get("sel", ""); oids = RC.selection(sel); entity = None
            if form.get("tid"):
                entity = TV.store_for(desk).get(form["tid"])["spec"]["entity"]
            spec = {k: form[k] for k in ("to_scale", "oid", "quote", "quote_sha", "kind", "field", "document", "explanation") if form.get(k)}
            r = RC.save(desk, rec, oids, form.get("act", ""), form.get("op", "NONE"), spec, form.get("preview_id", ""), note=form.get("note", ""), question=form.get("tid") or None, entity=entity)
            P.add_member(desk, rec, {"kind": "RECON", "id": r["id"], "rev": r["revision"], "label": r["name"]}); return _redirect("/project/recon", lang, pid=rec["id"], rec=r["id"])
        if path == "/project/bridge/save":
            oids = [o for o in form.get("sel", "").split(",") if o]; r = BR.save(desk, rec, oids, form.get("op", ""), form.get("preview_id", ""), recon_id=form.get("rd") or None, note=form.get("note", ""))
            P.add_member(desk, rec, {"kind": "BRIDGE", "id": r["id"], "rev": r["revision"], "label": r["name"]}); return _redirect("/project/bridge", lang, pid=rec["id"], rec=r["id"])
        if path == "/project/calendar/new":
            lbl = R.clean_text(form.get("label", ""), 200)
            if not lbl:
                raise DeltaRefusal("CALENDAR_INPUT", "give the calendar a name; nothing was created")
            cal = {"schema": PC.NEW_CALENDAR_SCHEMA, "label": lbl, "fictional": R.is_isolated(desk.root), "currency": form.get("currency", "").strip(), "unit": form.get("unit", "").strip(), "accounts": [{"key": "unrestricted", "label": "Usable cash" if lang == "en" else "Trésorerie utilisable", "opening": form.get("opening", "").strip(), "allowed_uses": ["debt", "operations", "project"], "restriction_basis": "IMPLEMENTATION_LIMIT"}], "items": []}
            r = PC.save(desk, cal, name=lbl, project=rec["id"]); P.add_member(desk, rec, {"kind": "SCHEDULE", "id": r["id"], "rev": r["revision"], "label": lbl}); return _redirect("/project/calendar", lang, pid=rec["id"], sc=r["id"])
        if path == "/project/calendar/save":
            return _save_calendar(desk, rec, form, lang)
        if path == "/project/explore/run":
            c = R.ResearchStore(desk.root).get(form["sc"], int(form["rev"])); axes = [{"item": form["item"], "field": form.get("fld"), "values": [v for v in form.get("vals", "").split(",") if v.strip()]}]
            if form.get("item2") and form.get("vals2", "").strip():
                axes.append({"item": form["item2"], "field": form.get("fld2"), "values": [v for v in form["vals2"].split(",") if v.strip()]})
            req = F.request(c["body"], axes, op=form.get("opv", ">="), threshold=form.get("thr", "0"), max_evaluations=int(form.get("cap") or 100))
            fr = F.save(desk, c, req, project=rec["id"], name=f'{c["name"]} · {form.get("vals", "")[:40]}'); P.add_member(desk, rec, {"kind": "FRONTIER", "id": fr["id"], "rev": fr["revision"], "label": fr["name"]}) if not any(m["kind"] == "FRONTIER" and m["id"] == fr["id"] for m in rec["body"]["members"]) else None; return _redirect("/project/explore", lang, pid=rec["id"], fr=fr["id"])
        if path == "/project/explore/open":
            r = F.reopen_point(desk, R.ResearchStore(desk.root).get(form["fr"]), int(form["pt"])); P.add_member(desk, rec, {"kind": "SCHEDULE", "id": r["id"], "rev": r["revision"], "label": r["name"]}); return _redirect("/project/calendar", lang, pid=rec["id"], sc=r["id"])
        if path in ("/project/plan/add", "/project/plan/edit", "/project/plan/evaluate"):
            return _plan_post(desk, rec, path, form, lang)
        if path == "/project/batch/add":
            b = PV._copy(rec); rows = b.get("batch_draft") or []; per = {"start": form["ps"], "end": form["pe"]} if form.get("ps") and form.get("pe") else None; sha = form.get("source") or ""
            rows.append({"id": f"r{1 + max([int(r_['id'][1:]) for r_ in rows] or [0])}", "target": form.get("target"), "item": form.get("item", "").strip(), "field": form.get("field", "amount"), "new": form.get("new", "").strip(), "source": {"sha": sha} if sha else None, "period": per}); b["batch_draft"] = rows; P.revise(desk, rec, b); return _redirect("/project/batch", lang, pid=rec["id"])
        if path == "/project/batch/save":
            sel = [s_ for s_ in form.get("sel_ids", "").split(",") if s_]; out = BA.save(desk, rec, rec["body"].get("batch_draft") or [], sel, form.get("preview_id", ""), note=form.get("note", "")); return _redirect("/project/checkpoint", lang, pid=rec["id"], ck=out["checkpoint"]["id"])
        if path == "/project/conflicts/explain":
            que = CF.build(desk, rec); it = next((i for i in que["items"] if i["key"] == form.get("k")), None)
            if it is None:
                raise DeltaRefusal("CONFLICT_INPUT", "that comparison is no longer available; nothing was saved")
            CF.explain(desk, rec, it, form.get("kind", ""), form.get("text", "")); return _redirect("/project/conflicts", lang, pid=rec["id"], k=form["k"])
        if path == "/project/workbook/export":
            m = next((m_ for m_ in rec["body"]["members"] if m_["kind"] == "QUESTION" and m_["id"] == form.get("tid")), None); sc = next((s_ for s_ in _schedules(desk, rec) if s_["id"] == form.get("sc")), None)
            if m is None or sc is None:
                raise DeltaRefusal("WB_MAPPING", "choose a question and a calendar in this project")
            version = int(m["rev"]) if m.get("rev") else TV.store_for(desk).get(m["id"])["version"]
            mapping = {k[4:]: {"item": v, "field": "amount"} for k, v in form.items() if k.startswith("map_") and v}
            if not mapping:
                raise DeltaRefusal("WB_MAPPING", "map at least one cell to a calendar item; nothing was exported")
            WR.export(desk, rec, form["tid"], version, sc, mapping, lang=lang); return _redirect("/project/workbook", lang, pid=rec["id"])
        if path == "/project/workbook/save":
            wf = WV._safe(form.get("wf", "")); data = WV.read_inbox(desk, wf); ins = WR.inspect(desk, data, wf); WR.require_project(ins, rec["id"])   # R03-49 wp
            out = WR.save_scenario(desk, ins, [n for n in form.get("names_csv", "").split(",") if n], form.get("preview_id", ""))
            m_ = {"kind": "SCHEDULE", "id": out["schedule"]["id"], "rev": out["schedule"]["revision"], "label": out["schedule"]["name"]}
            if not any((x_["kind"], x_["id"], x_.get("rev")) == ("SCHEDULE", m_["id"], m_["rev"]) for x_ in rec["body"]["members"]):      # R03-35: a repeated save (one record in the store) opens the saved calendar
                P.add_member(desk, rec, m_)
            return _redirect("/project/calendar", lang, pid=rec["id"], sc=out["schedule"]["id"])
        if path == "/project/checkpoint/save":
            ck, _r = CK.checkpoint_and_attach(desk, rec, note=form.get("note", "")); return _redirect("/project/checkpoint", lang, pid=rec["id"], ck=ck["id"])
        if path == "/project/fork":
            from v9.delta import pfork as PF                                                   # R03-15: the checkpoint page's fork now copies the complete closure
            st = R.ResearchStore(desk.root); ck = st.get(form["ck"], int(form["ckr"]) if form.get("ckr", "").isdecimal() else None); name = R.clean_text(form.get("name", ""), 160)
            if not name:
                raise DeltaRefusal("PROJECT_INPUT", "a fork needs a name; nothing was written")
            f = PF.fork(desk, ck, name=name, token=PF.preview(desk, ck, name=name)["token"]); return _redirect("/project", lang, pid=f["project"])
        return ("html", 404, b"not found")
    except (DeltaRefusal, ValueError, KeyError, ArithmeticError) as exc:
        from v9.delta import web as _web
        if _web._stored_fault(exc, form):                                       # R03-39 W02: a damaged stored file, not the user's input
            raise
        msg = V.refusal(exc, lang) if isinstance(exc, DeltaRefusal) else ("Saisie invalide\u00a0: " if lang == "fr" else "Invalid input: ") + str(exc)
        target = {"/projects/create": PV.v_projects, "/projects/template/import": PV.v_projects, "/projects/template/save": PV.v_project, "/project/member/add": PV.v_project, "/project/member/remove": PV.v_project, "/project/action": PV.v_project, "/project/obs/add": PV.v_doc, "/project/obs/remove": PV.v_sources, "/project/recon/save": PV.v_recon, "/project/bridge/save": v_bridge, "/project/calendar/new": v_calendar, "/project/calendar/save": v_calendar, "/project/explore/run": v_explore, "/project/explore/open": v_explore, "/project/plan/add": v_plan, "/project/plan/edit": v_plan, "/project/plan/evaluate": v_plan, "/project/batch/add": v_batch, "/project/batch/save": v_batch, "/project/conflicts/explain": v_conflicts, "/project/workbook/export": v_workbook, "/project/workbook/save": v_workbook, "/project/checkpoint/save": v_checkpoints, "/project/fork": v_checkpoint}.get(path)
        code_ = exc.code if isinstance(exc, DeltaRefusal) else None
        if target is None or (not form.get("pid") and target is not PV.v_projects):
            page = V.shell(lang, "YUCLAW", f'<p class="flash" role="alert">{e(msg)}</p>', {})
            return ("html", 409, _with_refusal_code(page, code_) if code_ else page)
        return back(target, msg, refusal_code=code_)


CAL_T = {"exact": {"en": "Calculation: exact (payment-calendar/2, yuclaw.calc-precision/exact-1). Balances, shortfalls and payment status are calculated and recorded without rounding; an amount with no terminating decimal (for example a 30/360 coupon) gives no answer rather than a rounded one.",
                   "fr": "Calcul : exact (payment-calendar/2, yuclaw.calc-precision/exact-1). Soldes, manques et statut des paiements sont calculés et enregistrés sans arrondi ; un montant sans décimale finie (par exemple un coupon 30/360) ne donne pas de réponse plutôt qu’une réponse arrondie."},
         "legacy": {"en": "Calculation: recorded precision (payment-calendar/1): this version writes balances and shortfalls to 6 decimals of its unit (one dollar in USD millions) and is kept as recorded.",
                    "fr": "Calcul : précision enregistrée (payment-calendar/1) : cette version écrit soldes et manques à 6 décimales de son unité (un dollar en millions de USD) et reste telle qu’enregistrée."},
         "prev": {"en": "Exact calculation of this same calendar (preview, nothing saved)", "fr": "Calcul exact de ce même calendrier (aperçu, rien n’est enregistré)"},
         "rec": {"en": "As recorded", "fr": "Tel qu’enregistré"}, "ex": {"en": "Exact", "fr": "Exact"}, "same": {"en": "Same answer under the exact contract.", "fr": "Même réponse selon le contrat exact."},
         "save": {"en": "Save a new version under the exact contract", "fr": "Enregistrer une nouvelle version selon le contrat exact"},
         "note": {"en": "The recorded version stays as it is; saving creates a new version (no reverse migration).", "fr": "La version enregistrée reste telle quelle ; l’enregistrement crée une nouvelle version (aucune migration inverse)."}}


QH_T = {"h": {"en": "A stated exchange-rate quotation that this calendar's format does not declare", "fr": "Un sens de cotation du taux de change indiqué, que le format de ce calendrier ne déclare pas"},
        "lead": {"en": "{items}: the rate is stated as item currency per {ccy} (from_per_to, divided), but {schema} does not declare that quotation. YUCLAW reads it as stated since R03-38. Versions before R03-38 ignored the statement and multiplied the rate: if this calendar was opened, checked or exported with such a version, that version gave the result marked “history” below. That result is kept only as history: it is not a valid answer. The saved calendar has not been changed.",
                 "fr": "{items} : le taux est indiqué en devise de l’élément par {ccy} (from_per_to, divisé), mais {schema} ne déclare pas ce sens de cotation. YUCLAW le lit tel qu’il est indiqué depuis R03-38. Les versions antérieures à R03-38 ignoraient cette indication et multipliaient le taux : si ce calendrier a été ouvert, vérifié ou exporté avec une telle version, elle a donné le résultat marqué « historique » ci-dessous. Ce résultat n’est conservé qu’à titre historique : ce n’est pas une réponse valable. Le calendrier enregistré n’a pas été modifié."},
        "cur": {"en": "Current reading (rate as stated, divided)", "fr": "Lecture actuelle (taux tel qu’indiqué, divisé)"},
        "old": {"en": "History: versions before R03-38 (rate multiplied) — not a valid answer", "fr": "Historique : versions antérieures à R03-38 (taux multiplié) — pas une réponse valable"},
        "same": {"en": "Both readings give the same result for this calendar.", "fr": "Les deux lectures donnent le même résultat pour ce calendrier."},
        "save": {"en": "Save a new version under payment-calendar/3 (declares the quotation)", "fr": "Enregistrer une nouvelle version au format payment-calendar/3 (déclare le sens de cotation)"},
        "note": {"en": "The new version carries the same items, rates and dates; versions before R03-40 refuse payment-calendar/3 instead of multiplying. The saved version stays as it is.",
                 "fr": "La nouvelle version reprend les mêmes éléments, taux et dates ; les versions antérieures à R03-40 refusent payment-calendar/3 au lieu de multiplier. La version enregistrée reste telle quelle."},
        "note1": {"en": "Use the exact-contract button below: the new version is saved under payment-calendar/3, which declares the quotation; versions before R03-40 refuse it instead of multiplying.",
                  "fr": "Utilisez le bouton du contrat exact ci-dessous : la nouvelle version est enregistrée au format payment-calendar/3, qui déclare le sens de cotation ; les versions antérieures à R03-40 la refusent au lieu de multiplier."}}


def _quotation_history_html(cal, lang, pid, c, csrf, latest_rev=None) -> str:
    """R03-41 wa: a payment-calendar/1 or /2 with an undeclared 'from_per_to' rate: the current reading, the pre-R03-38 reading as history
    (marked not a valid answer) and the explicit migration to payment-calendar/3. Nothing is saved by showing it."""
    h = PC.quotation_history(cal)
    if h is None:
        return ""
    Lg = "fr" if lang == "fr" else "en"
    def fmt(r):
        if r.get("refused"):
            return r["refused"]
        ff = r.get("first_failure") or {}
        return f'{r["status"]} · {num(r["slack"], lang)} · ' + (f'{ff.get("id")} {num(ff.get("shortfall"), lang)}' if ff else "—")
    cur, old = h["current"], h["before_r03_38"]
    o = [f'<section data-quotation-history="{e("CHANGED" if h["changed"] else "SAME")}" data-quotation-items="{e(",".join(h["items"]))}"><h3>{e(QH_T["h"][Lg])}</h3>',
         f'<p>{e(QH_T["lead"][Lg].format(items=", ".join(h["items"]), ccy=cal.get("currency"), schema=cal.get("schema")))}</p>',
         f'<div class="tw" role="region" aria-label="{e(QH_T["h"][Lg])}" tabindex="0"><table>',
         f'<tr><th scope="row">{e(QH_T["cur"][Lg])}</th><td data-quotation-current="{e(cur.get("status") or cur.get("refused") or "")}:{e(cur.get("slack") or "")}">{e(fmt(cur))}</td></tr>',
         f'<tr><th scope="row">{e(QH_T["old"][Lg])}</th><td data-quotation-history-value="{e(old.get("status") or old.get("refused") or "")}:{e(old.get("slack") or "")}" data-valid-answer="false"><s>{e(fmt(old))}</s></td></tr></table></div>',
         "" if h["changed"] else f'<p class="mut">{e(QH_T["same"][Lg])}</p>']
    if cal.get("schema") == PC.SCHEMA_EXACT:
        o.append(f'<form method="post" action="{e(K.href("/project/calendar/save", lang, {}))}">{hid("csrf", csrf)}{hid("pid", pid)}{hid("sc", c["id"])}{hid("rev", c["revision"])}{hid("latest", latest_rev if latest_rev is not None else c["revision"])}'
                 f'<button name="mode" value="exact">{e(QH_T["save"][Lg])}</button></form><p class="mut">{e(QH_T["note"][Lg])}</p>')
    else:
        o.append(f'<p class="mut">{e(QH_T["note1"][Lg])}</p>')
    return "".join(o) + "</section>"


OFX_T = {"en": {"h": "Convert account openings stated in another currency (optional, payment-calendar/4)", "rate": "Rate", "date": "Rate date", "src": "Rate source",
                "conv": "Quoted as", "to_per_from": "{cal} per {ac} (multiplied)", "from_per_to": "{ac} per {cal} (divided)", "go": "Save a new version that converts these openings",
                "note": "Nothing changes until you save. The new version is saved as payment-calendar/4: each opening is converted with the rate you state, and earlier versions of YUCLAW refuse it. This version stays as it is. Without a rate this choice cannot be made: the answer stays not decided."},
         "fr": {"h": "Convertir les ouvertures de compte indiquées dans une autre devise (facultatif, payment-calendar/4)", "rate": "Taux", "date": "Date du taux", "src": "Source du taux",
                "conv": "Sens de cotation", "to_per_from": "{cal} par {ac} (multiplié)", "from_per_to": "{ac} par {cal} (divisé)", "go": "Enregistrer une nouvelle version qui convertit ces ouvertures",
                "note": "Rien ne change avant l’enregistrement. La nouvelle version est enregistrée au format payment-calendar/4 : chaque ouverture est convertie au taux que vous indiquez, et les versions antérieures de YUCLAW la refusent. Cette version reste telle quelle. Sans taux, ce choix est impossible : la réponse reste non tranchée."}}


def _opening_fx_form(cal, lang, pid, c, csrf, latest_rev=None) -> str:
    """R03-48 wf (XF1-PAYCAL-ACCT-CCY-01; owner choice CAL-OPENING-FX stays open): an explicit, per-calendar opt-in that saves a NEW revision
    under payment-calendar/4 converting each foreign-currency opening with a stated dated rate. Offered only where a /1-/3 calendar has such an account."""
    acc = PC.foreign_accounts(cal)
    if not acc or PC.converts_openings(cal) or c is None:
        return ""
    L = "fr" if lang == "fr" else "en"; t = OFX_T[L]; ccy = cal.get("currency")
    rows = "".join(f'<fieldset data-ofx-account="{e(a_["key"])}"><legend>{e(a_.get("label") or a_["key"])} · {e(num(a_.get("opening"), lang))} {e(a_["currency"])}</legend><div class="grid">'
                   f'<label>{e(t["rate"])}<input name="ofx_rate_{e(a_["key"])}"></label><label>{e(t["date"])}<input name="ofx_date_{e(a_["key"])}" placeholder="YYYY-MM-DD"></label>'
                   f'<label>{e(t["src"])}<input name="ofx_src_{e(a_["key"])}"></label><label>{e(t["conv"])}<select name="ofx_conv_{e(a_["key"])}">'
                   + "".join(f'<option value="{k}">{e(t[k].format(cal=ccy, ac=a_["currency"]))}</option>' for k in PC.FX_CONVENTIONS) + "</select></label></div></fieldset>" for a_ in acc)
    return (f'<section data-calendar-opening-fx="OFFERED"><h3>{e(t["h"])}</h3><form method="post" action="{e(K.href("/project/calendar/save", lang, {}))}">{hid("csrf", csrf)}{hid("pid", pid)}{hid("sc", c["id"])}'
            f'{hid("rev", c["revision"])}{hid("latest", latest_rev if latest_rev is not None else c["revision"])}{rows}<button name="mode" value="opening_fx">{e(t["go"])}</button></form><p class="mut">{e(t["note"])}</p></section>')


def _calendar_contract_html(cal, lang, pid, c, csrf, latest_rev=None) -> str:
    from v9.delta import fxdisclose as FXD                                          # R03-42 lead (WA-D4/WA-D5): read-time input notes on the calendar page itself
    return _quotation_history_html(cal, lang, pid, c, csrf, latest_rev) + FXD.input_notes_html(cal, lang) + FXD.strict_html(cal, lang) + FXD.conversions_html(cal, lang) + _calendar_contract_core(cal, lang, pid, c, csrf, latest_rev) + _opening_fx_form(cal, lang, pid, c, csrf, latest_rev)   # R03-43 xc: per-item quotation and rate used


# R03-48 wf (XF1-PAYCAL-ACCT-CCY-01): the result headline when an opening in another currency is counted without conversion (payment-calendar/1-/3)
ACCT_CCY_T = ("Not decided: the opening of {a} is in another currency and is counted as calendar currency without conversion, so these inputs do not say whether every payment is met.",
              "Non tranché : l’ouverture de {a} est dans une autre devise et elle est comptée dans la devise du calendrier sans conversion ; ces données ne disent donc pas si chaque paiement est couvert.",
              "Unconverted reading only (not an answer): first payment short",
              "Lecture sans conversion seulement (pas une réponse) : premier paiement non couvert",
              "The unconverted reading meets every payment; it is not an answer.",
              "La lecture sans conversion couvre chaque paiement ; ce n’est pas une réponse.")
CAL4_T = {"en": "Exact calendar contract with converted openings (payment-calendar/4, chosen for this calendar): an account opening stated in another currency is converted with its stated dated rate (shown above), never counted one for one; amounts are exact and a value with no terminating decimal is refused. Earlier versions of YUCLAW refuse this calendar.",
          "fr": "Contrat de calendrier exact avec ouvertures converties (payment-calendar/4, choisi pour ce calendrier) : l’ouverture d’un compte indiquée dans une autre devise est convertie au taux daté indiqué (voir plus haut), jamais comptée une pour une ; les montants sont exacts et une valeur sans décimale finie est refusée. Les versions antérieures de YUCLAW refusent ce calendrier."}


def _calendar_contract_core(cal, lang, pid, c, csrf, latest_rev=None) -> str:
    L = "fr" if lang == "fr" else "en"
    if PC.converts_openings(cal):
        return f'<p class="mut" data-calendar-contract="{e(PC.SCHEMA_OPENING_FX)}" data-precision="yuclaw.calc-precision/exact-1">{e(CAL4_T[L])}</p>'
    if PC.calendar_exact(cal):
        if cal.get("schema") == PC.SCHEMA_QUOTED:                                   # R03-40 wc: the version it is saved under, and why
            q_ = (" Ce calendrier est enregistré au format payment-calendar/3 parce qu’un taux y est coté en devise de l’élément par devise du calendrier (divisé)\u00a0; les versions antérieures de YUCLAW le refusent au lieu de le multiplier."
                  if L == "fr" else " This calendar is saved as payment-calendar/3 because a rate in it is quoted as item currency per calendar currency (divided); earlier versions of YUCLAW refuse it instead of multiplying.")
            return f'<p class="mut" data-calendar-contract="{e(PC.SCHEMA_QUOTED)}" data-precision="yuclaw.calc-precision/exact-1">{e(CAL_T["exact"][L].replace("payment-calendar/2", "payment-calendar/3") + q_)}</p>'
        return f'<p class="mut" data-calendar-contract="{e(PC.SCHEMA_EXACT)}" data-precision="yuclaw.calc-precision/exact-1">{e(CAL_T["exact"][L])}</p>'
    o = [f'<p class="mut" data-calendar-contract="{e(PC.SCHEMA)}" data-precision="LEGACY_6DP">{e(CAL_T["legacy"][L])}</p>']
    try:
        m = PC.migrate_preview(cal)
    except DeltaRefusal:
        return "".join(o)
    fmt = lambda r: "—" if r is None else f'{r["status"]} · {num(r["slack"], lang)} · ' + (f'{(r["first_failure"] or {}).get("id")} {num((r["first_failure"] or {}).get("shortfall"), lang)}' if r.get("first_failure") else "—")
    o.append(f'<section data-calendar-migration="{e("CHANGED" if m["changed"] else "SAME")}"><h3>{e(CAL_T["prev"][L])}</h3><div class="tw" role="region" aria-label="{e(CAL_T["prev"][L])}" tabindex="0"><table>'
             f'<tr><th scope="row">{e(CAL_T["rec"][L])}</th><td data-cal-before="{e((m["before"] or {}).get("status") or "")}:{e(((m["before"] or {}).get("first_failure") or {}).get("shortfall") or "")}">{e(fmt(m["before"]))}</td></tr>'
             f'<tr><th scope="row">{e(CAL_T["ex"][L])}</th><td data-cal-after="{e((m["after"] or {}).get("status") or m["refused"] or "")}:{e(((m["after"] or {}).get("first_failure") or {}).get("shortfall") or "")}">{e(fmt(m["after"]) if m["after"] else (m["refused"] or ""))}</td></tr></table></div>'
             + ("" if m["changed"] else f'<p class="mut">{e(CAL_T["same"][L])}</p>')
             + f'<form method="post" action="{e(K.href("/project/calendar/save", lang, {}))}">{hid("csrf", csrf)}{hid("pid", pid)}{hid("sc", c["id"])}{hid("rev", c["revision"])}{hid("latest", latest_rev if latest_rev is not None else c["revision"])}<button name="mode" value="exact">{e(CAL_T["save"][L])}</button></form><p class="mut">{e(CAL_T["note"][L])}</p></section>')
    return "".join(o)


def _calendar_base(desk, c, form, candidate) -> dict | None:
    """R0339-IR-04: an edit or a migration saves over the latest revision only when the page saw that revision ('latest' in the form).
    Returns the latest record when the candidate is identical to it (a repeat: nothing is written), None when the save may proceed."""
    latest = R.ResearchStore(desk.root).history(c["id"])[-1]
    if PC.digest(V.PC_cal(latest)) == PC.digest(candidate):
        return latest
    if not str(form.get("latest", "")).isdecimal():
        raise DeltaRefusal("CALENDAR_BASE_MISSING", "this save does not say which saved revision it started from; open the latest revision and save again from there; nothing was saved")
    if int(form["latest"]) != latest["revision"]:
        raise DeltaRefusal("CALENDAR_NEWER_SAVED", f"a newer revision (r{latest['revision']}) of this calendar was saved after this page was opened; open the latest revision and save again from there; nothing was saved")
    return None


def _save_calendar(desk, rec, form, lang):
    c = R.ResearchStore(desk.root).get(form["sc"], int(form["rev"])); cal = V.PC_cal(c); cal = json.loads(json.dumps(cal))
    if form.get("mode") == "exact":                                               # R03-34 W03: explicit migration to the exact contract -> a NEW revision
        new = PC.migrate_preview(cal)["calendar"] if not PC.calendar_exact(cal) else cal
        if PC.undeclared_quotation(cal):                                          # R03-41 wa: the explicit migration declares the stated quotation (/3)
            new = json.loads(json.dumps(new)); new["schema"] = PC.SCHEMA_QUOTED
            new["migration"] = dict(new.get("migration") or {"from": cal["schema"]}, to=PC.SCHEMA_QUOTED, quotation_declared=PC.undeclared_quotation(cal))
        same = _calendar_base(desk, c, form, new); latest = R.ResearchStore(desk.root).history(c["id"])[-1]
        if same is not None:                                                      # an unchanged repeat (e.g. a second click) writes nothing
            return _redirect("/project/calendar", lang, pid=rec["id"], sc=same["id"], rev=same["revision"])
        r = PC.save(desk, new, parent=latest, name=c["name"], project=rec["id"])
        b = json.loads(json.dumps(rec["body"]))
        for m in b["members"]:
            if m["kind"] == "SCHEDULE" and m["id"] == c["id"]:
                m["rev"] = r["revision"]
        if b != rec["body"]:
            P.revise(desk, rec, b)
        return _redirect("/project/calendar", lang, pid=rec["id"], sc=r["id"], rev=r["revision"])
    if form.get("mode") == "opening_fx":                                          # R03-48 wf: explicit opt-in -> a NEW revision under payment-calendar/4
        new = json.loads(json.dumps(cal)); src_schema = cal["schema"]; new["schema"] = PC.SCHEMA_OPENING_FX
        for a_ in PC.foreign_accounts(new):
            k = a_["key"]
            a_["opening_fx"] = {"rate": (form.get(f"ofx_rate_{k}") or "").strip() or None, "rate_date": (form.get(f"ofx_date_{k}") or "").strip() or None,
                                "rate_source": (form.get(f"ofx_src_{k}") or "").strip() or None, "convention": form.get(f"ofx_conv_{k}")}
        new["migration"] = {"from": src_schema, "to": PC.SCHEMA_OPENING_FX, "openings_converted": [a_["key"] for a_ in PC.foreign_accounts(new)]}
        PC.run(new)                                                               # typed refusal (FX_UNAVAILABLE, CALENDAR_INPUT, CALC_PRECISION) before anything is written
        same = _calendar_base(desk, c, form, new); latest = R.ResearchStore(desk.root).history(c["id"])[-1]
        if same is not None:
            return _redirect("/project/calendar", lang, pid=rec["id"], sc=same["id"], rev=same["revision"])
        r = PC.save(desk, new, parent=latest, name=c["name"], project=rec["id"])
        b = json.loads(json.dumps(rec["body"]))
        for m in b["members"]:
            if m["kind"] == "SCHEDULE" and m["id"] == c["id"]:
                m["rev"] = r["revision"]
        if b != rec["body"]:
            P.revise(desk, rec, b)
        return _redirect("/project/calendar", lang, pid=rec["id"], sc=r["id"], rev=r["revision"])
    for i in cal["items"]:
        sid = i["id"]
        if f"d_{sid}" in form or f"a_{sid}" in form:
            d_ = form.get(f"d_{sid}", "").strip(); i["date"] = d_ or None
            if form.get(f"a_{sid}", "").strip():
                i["amount"] = form[f"a_{sid}"].strip()
            if form.get(f"s_{sid}") in PC.STATUSES:
                i["status"] = form[f"s_{sid}"]
    if form.get("new_kind"):
        n = 1 + len(cal["items"]); iid = f"event{n}"
        while any(i["id"] == iid for i in cal["items"]):
            n += 1; iid = f"event{n}"
        src = form.get("new_source") or ""; item = {"id": iid, "kind": form["new_kind"], "date": form.get("new_date", "").strip() or None, "amount": form.get("new_amount", "").strip(), "label": form.get("new_label", "").strip() or iid, "status": form.get("new_status", "ASSUMED")}
        if form["new_kind"] == "receipt":
            item["account"] = form.get("new_account")
        elif form["new_kind"] == "payment":
            item["use"] = form.get("new_use", "").strip() or "debt"
        else:
            item["from"] = form.get("new_from"); item["to"] = form.get("new_to")
        if src.startswith("bridge:"):
            item["source"] = {"bridge": src[7:]}
        elif src.startswith("oid:"):
            item["source"] = {"oid": src[4:]}
        if form.get("new_currency", "").strip():
            item["currency"] = form["new_currency"].strip()
        if form.get("new_freq"):
            item["recurrence"] = {"freq": form["new_freq"], "count": int(form.get("new_count") or 0)}
        if form.get("new_unknown", "").strip():
            item["unknown_prerequisite"] = form["new_unknown"].strip(); item["date"] = None
        if form.get("new_ps") and form.get("new_pe"):
            item["period"] = {"start": form["new_ps"], "end": form["new_pe"]}
        cal["items"].append(item)
    PC.validate(cal)
    if form.get("mode") == "alternative":
        r = PC.save(desk, cal, derived_from={"from_calendar": {"id": c["id"], "rev": c["revision"]}}, name=f'{c["name"]} · {"variante" if lang == "fr" else "alternative"}', project=rec["id"]); P.add_member(desk, rec, {"kind": "SCHEDULE", "id": r["id"], "rev": r["revision"], "label": r["name"]})
    else:
        same = _calendar_base(desk, c, form, cal)
        if same is not None:                                                      # R0339-IR-04: an identical repeat writes nothing
            return _redirect("/project/calendar", lang, pid=rec["id"], sc=same["id"], rev=same["revision"])
        r = PC.save(desk, cal, parent=R.ResearchStore(desk.root).history(c["id"])[-1], name=c["name"], project=rec["id"])
        b = json.loads(json.dumps(rec["body"]))
        for m in b["members"]:
            if m["kind"] == "SCHEDULE" and m["id"] == c["id"]:
                m["rev"] = r["revision"]
        P.revise(desk, rec, b)
    return _redirect("/project/calendar", lang, pid=rec["id"], sc=r["id"], rev=r["revision"])


def _plan_post(desk, rec, path, form, lang):
    plan = _plan(desk, rec)
    if plan is None:
        sc = _schedules(desk, rec); body = WP.blank(rec["id"], {"id": sc[-1]["id"], "rev": sc[-1]["revision"]} if sc else None); plan = WP.save(desk, body, name=f'{rec["name"]} work plan'); rec = P.add_member(desk, rec, {"kind": "WORKPLAN", "id": plan["id"], "rev": None, "label": plan["name"]})
    body = plan["body"]
    if path == "/project/plan/add":
        alts = []
        for i, line in enumerate((form.get("alts") or "").splitlines()):
            parts = [p_.strip() for p_ in line.split("|")]
            if len(parts) == 4:
                alts.append({"id": f"alt{i + 1}", "label": parts[0], "changes": [{"item": parts[1], "field": parts[2], "value": parts[3]}]})
            elif line.strip():
                raise DeltaRefusal("WORKPLAN_INPUT", f"alternative line {i + 1} needs four parts separated by |")
        body = WP.add_task(body, field=form.get("field", ""), document=form.get("document", ""), affects=form.get("affects", ""), alternatives=alts, purpose=form.get("purpose", "CHANGES_CONDITION"))
    elif path == "/project/plan/edit":
        body = WP.edit_task(body, form.get("t_id", ""), status=form.get("status"), note=form.get("note"), candidate=form.get("candidate"))
    else:
        c = R.ResearchStore(desk.root).get(form["sc"], int(form["rev"])); ev = WP.evaluate(V.PC_cal(c), body["tasks"], op=form.get("opv", ">="), threshold=form.get("thr", "0"), max_evals=int(form.get("cap") or 256)); body = dict(body, evaluation=ev, calendar={"id": c["id"], "rev": c["revision"]})
    WP.save(desk, body, parent=R.ResearchStore(desk.root).history(plan["id"])[-1], name=plan["name"])
    return _redirect("/project/plan", lang, pid=rec["id"])


def plan_download(desk, q, fmt):
    rec = _rec(desk, q); pl = _plan(desk, rec)
    if pl is None:
        raise DeltaRefusal("WORKPLAN_INPUT", "no plan yet")
    return (WP.to_csv(pl["body"], project_id=rec["id"]), "text/csv; charset=utf-8", f'{rec["id"]}_plan.csv') if fmt == "csv" else (WP.to_json(pl["body"], rec["id"]), "application/json", f'{rec["id"]}_plan.json')


def workbook_file(desk, q):
    rec = _rec(desk, q); r = R.ResearchStore(desk.root).get(q1(q, "wr"))
    if r["body"].get("kind") != "EXPORT" or r["body"]["project"] != rec["id"]:
        raise DeltaRefusal("WB_RETURN", "not an export of this project")
    return (WR._dir(desk) / r["body"]["file"]).read_bytes(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", r["body"]["file"]

# R03-43 xl: French typography (’ and U+00A0 before ; : ! ?) of this module's French display tables; keys, codes and stored records unchanged
from v9.delta import frtypo as _frtypo  # noqa: E402
_frtypo.fr_tables(X, STATUS, FINDINGS, BRIDGE_WHY, TOQ, UNSUPPORTED, CAL_T, RET_ID, PKG_SCOPE)
_frtypo.fr_values(ROW_WHY_FR)
