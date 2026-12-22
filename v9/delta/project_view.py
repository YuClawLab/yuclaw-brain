"""Browser pages for saved research projects (V10 R03-13). Plain language first; digests and internal states go under technical details. Everything here is draft research: a saved draft is not a fact review, a source adoption or an approval, and it cannot act on a real decision.
No script: forms and links only. Selection, project and language stay in the URL so a language switch or a refused action does not lose them."""
from __future__ import annotations

import json
from decimal import Decimal

from v9.delta import batch as BA, bridges as BR, conflicts as CF, desk as K, fxdisclose as FXD, observation as O, paycal as PC, pcheck as CK, recon as RC, research as R, rproject as P, source_view as SV, srcindex as SI, tables as TB
from v9.delta.contracts import DeltaRefusal

X = {"en": {"projects": "Research projects", "lead": "A project keeps one research question with the records, source passages and draft results behind it. It groups records that already exist. Saving a project decides nothing and approves nothing.", "new": "New project", "name": "Project name", "question": "Research question", "cutoff": "Information cutoff (YYYY-MM-DD, optional)", "create": "Create draft project", "none": "No projects yet.", "no_members": "No records in this project yet. Ask a question from this project, or add a saved record below by its reference.", "open": "Open", "fictional_ws": "Practice workspace: fictional data only.",
            "what": "What is being investigated", "result": "Dated result", "unresolved": "Still unresolved", "next_q": "Next source question", "changed": "What changed since the last checkpoint", "no_ck": "No checkpoint saved yet.", "unchanged": "Nothing substantive has changed since the last checkpoint.", "first_fail": "First payment that fails", "on": "on", "short": "short by", "holds": "every payment is met on these inputs", "end_arith": "Arithmetic end of the window if every payment were made", "cal_none": "No payment calendar in this project yet.", "open_cal": "Open the calendar",
            "members": "Records in this project", "kind": "Kind", "id": "Reference", "state": "State", "broken": "Reference broken", "ok": "Available", "remove": "Remove reference", "remove_note": "Removing a reference leaves the underlying record untouched.", "add_member": "Add a reference", "ref_id": "Reference ID", "ref_rev": "Version (optional)", "add": "Add", "repair": "Repair: remove this reference or restore the record it names.",
            "shelf": "Source observations on this project's shelf", "no_shelf": "Nothing on the shelf yet. Open a source below and tick the cells you need.", "doc": "Document", "where": "Where", "value": "Value", "of_doc": "from", "sources": "Sources", "actions": "Next actions", "action_add": "Add action", "done": "Done", "up": "Move up", "etf": "Fund links", "fund": "Fund", "company": "Company", "basis": "Basis", "weight": "Weight", "snapshot": "Snapshot", "no_etf": "No fund is linked to this project.", "not_buy": "Links organize research. They are not a ranking, a mandate or a suggestion to buy.",
            "legend": "These are separate. A draft can have its calculation reproduced and its source located and still be unresolved or unreviewed by you.", "tools": "Work on this project", "t_sources": "Sources and the shelf", "t_recon": "Compare sources", "t_bridge": "Period bridge", "t_cal": "Payment calendar", "t_explore": "Explore boundaries", "t_plan": "Source questions", "t_batch": "Batch preview", "t_conf": "Conflicts", "t_wb": "Returned workbook", "t_ck": "Checkpoints", "t_pkg": "Reference package", "t_rep": "Completeness", "t_exp": "Event and derivation export", "t_fin": "Financing alternatives", "t_fund": "Funding plans", "t_rev": "Source revisions", "t_sens": "Sensitivity", "t_etf": "ETF relationships", "t_etfcmp": "Compare ETF returns", "t_hold": "Add a holdings snapshot", "t_events": "Dated events and listings", "t_cov": "Coverage register", "t_wbf": "Funding workbook", "t_fork": "Fork from a checkpoint", "tech": "Technical details", "project": "Project", "not_a_decision": "Draft only. Nothing here reviews a fact, adopts a source or approves anything.", "back": "Back to the project", "language_kept": "",
            "t_source_doc": "Choose cells from this document", "tbl": "Table", "tables": "Tables in this document", "pick_table": "Open table", "add_shelf": "Add selected cells to the shelf", "entity": "Entity", "metric": "Measure name (optional, labels your own reading)", "measure": "Stock or flow (optional)", "flow": "Flow over a period", "balance": "Balance at a date", "basis_lbl": "Accounting basis (optional)", "label": "Line", "headers": "Column", "unit": "Unit", "period": "Period", "row_note": "A cell's currency, scale and period come from the table itself; anything you label here is shown as your own.", "src_list": "Documents this project cites", "src_none": "No cited document yet. Add a question to the project, or open a document by its pin.", "search": "Search these documents", "search_btn": "Search", "search_note": "A hit is a place to look. It is not a checked number or an accepted fact.",
            "r_title": "Compare sources", "r_lead": "Up to four observations side by side. A missing value stays missing and is not treated as equal to another missing value.", "r_pick": "Choose up to four", "r_compare": "Compare", "no_sel": "Tick observations to compare.", "dims": "Comparison", "pairs": "How each pair compares", "pair": "Pair", "state_": "Result", "why": "Why", "next": "What to do", "not_stated": "not stated", "action": "Draft action", "op": "Calculation", "op_none": "No calculation", "op_rescale": "Rescale to a common scale", "op_negate": "Apply a documented sign convention", "scale": "Target scale", "conv_text": "Convention, quoted from a document", "conv_doc": "Quote is in document", "explain_k": "Convention type", "preview": "Preview", "preview_h": "Preview: nothing is saved yet", "save": "Save as a draft", "cancel": "Cancel", "stale": "This preview no longer matches its inputs. Nothing was saved; review the new preview.", "result_amt": "Result", "lineage": "How it was obtained", "keep_selection": "Your selection is kept.", "saved_drafts": "Saved drafts", "note": "Draft note", "op_refused": {"NOT_COMPARABLE": "Calculation refused: these observations are not the same quantity, so a common scale would hide the difference.", "NEEDS_TWO_VALUES": "Calculation refused: select at least two stated values.", "SCALE_NOT_EXACT": "Calculation refused: the rescale would not be exact.", "CHOOSE_ONE_SELECTED_VALUE": "Calculation refused: choose one of the selected values.", "CONVENTION_NOT_LOCATED": "Calculation refused: the quoted convention was not found in that document."}, "reopened": "Saved draft", "pin_ok": "Inputs still read as saved", "pin_bad": "An input can no longer be read as saved", "newer": "A newer version of a document exists. Your draft is unchanged.", "propose_new": "Start a new draft on that version", "field": "Unresolved field", "document": "Document needed", "explanation": "Explanation", "available": "Available from",
            "st": {"SAME_OBSERVATION": "The same cell", "LOCATOR_CONFLICT": "Conflicting readings of one cell", "SAME_AMOUNT": "Same quantity, same amount", "SCALE_EQUIVALENT": "Same amount after an exact scale change", "ROUNDING_COMPATIBLE": "Compatible once rounding is allowed for", "CONFLICT": "Different amounts for the same quantity", "DIFFERENT_SCOPE": "Not the same quantity", "INSUFFICIENT_INFORMATION": "Cannot be compared yet", "COMPARABLE": "comparable", "NOT_COMPARABLE": "not comparable"},
            "acts": {"RETAIN_ALTERNATIVES": "Keep the alternatives", "EXPLAIN_CONVENTION": "Explain a documented convention", "PROPOSE_BRIDGE": "Propose a period bridge", "SOURCE_QUESTION": "Record an unresolved source question"}},
     "fr": {"projects": "Projets de recherche", "lead": "Un projet réunit une question de recherche, les enregistrements, les passages sources et les résultats provisoires qui s'y rapportent. Il regroupe des enregistrements existants. Enregistrer un projet ne décide rien et n'approuve rien.", "new": "Nouveau projet", "name": "Nom du projet", "question": "Question de recherche", "cutoff": "Date limite d'information (AAAA-MM-JJ, facultatif)", "create": "Créer le projet provisoire", "none": "Aucun projet pour l'instant.", "no_members": "Aucun enregistrement dans ce projet pour l’instant. Posez une question depuis ce projet, ou ajoutez ci-dessous un enregistrement existant par sa référence.", "open": "Ouvrir", "fictional_ws": "Espace d'exercice : données fictives uniquement.",
            "what": "Objet de la recherche", "result": "Résultat daté", "unresolved": "Encore non résolu", "next_q": "Prochaine question documentaire", "changed": "Ce qui a changé depuis le dernier point de contrôle", "no_ck": "Aucun point de contrôle enregistré.", "unchanged": "Aucun changement de fond depuis le dernier point de contrôle.", "first_fail": "Premier paiement non couvert", "on": "le", "short": "manque", "holds": "chaque paiement est couvert avec ces données", "end_arith": "Fin de période arithmétique si chaque paiement était effectué", "cal_none": "Aucun calendrier de paiements dans ce projet.", "open_cal": "Ouvrir le calendrier",
            "members": "Enregistrements de ce projet", "kind": "Type", "id": "Référence", "state": "État", "broken": "Référence rompue", "ok": "Disponible", "remove": "Retirer la référence", "remove_note": "Retirer une référence ne modifie pas l'enregistrement.", "add_member": "Ajouter une référence", "ref_id": "Identifiant", "ref_rev": "Version (facultatif)", "add": "Ajouter", "repair": "Réparation : retirez cette référence ou restaurez l'enregistrement qu'elle désigne.",
            "shelf": "Observations sources de ce projet", "no_shelf": "Rien pour l'instant. Ouvrez une source ci-dessous et cochez les cellules utiles.", "doc": "Document", "where": "Emplacement", "value": "Valeur", "of_doc": "de", "sources": "Sources", "actions": "Prochaines actions", "action_add": "Ajouter une action", "done": "Fait", "up": "Monter", "etf": "Liens avec des fonds", "fund": "Fonds", "company": "Société", "basis": "Base", "weight": "Poids", "snapshot": "Date", "no_etf": "Aucun fonds n'est lié à ce projet.", "not_buy": "Ces liens servent à organiser la recherche. Ce n'est ni un classement, ni un mandat, ni une suggestion d'achat.",
            "legend": "Ces états sont distincts. Un brouillon peut avoir un calcul reproduit et une source localisée, tout en restant non résolu ou non revu par vous.", "tools": "Travailler sur ce projet", "t_sources": "Sources et observations", "t_recon": "Comparer les sources", "t_bridge": "Pont entre périodes", "t_cal": "Calendrier de paiements", "t_explore": "Explorer les limites", "t_plan": "Questions documentaires", "t_batch": "Aperçu par lot", "t_conf": "Conflits", "t_wb": "Classeur retourné", "t_ck": "Points de contrôle", "t_pkg": "Dossier de référence", "t_rep": "État d'avancement", "t_exp": "Export des événements et dérivations", "t_fin": "Options de financement", "t_fund": "Plans de financement", "t_rev": "Révisions de source", "t_sens": "Sensibilité", "t_etf": "Relations avec les FNB", "t_etfcmp": "Comparer des rendements de FNB", "t_hold": "Ajouter un relevé d'avoirs", "t_events": "Événements datés et inscriptions", "t_cov": "Registre de couverture", "t_wbf": "Classeur de financement", "t_fork": "Bifurquer depuis un point de contrôle", "tech": "Détails techniques", "project": "Projet", "not_a_decision": "Provisoire uniquement. Rien ici ne valide un fait, n'adopte une source ni n'approuve quoi que ce soit.", "back": "Retour au projet", "language_kept": "",
            "t_source_doc": "Choisir des cellules de ce document", "tbl": "Tableau", "tables": "Tableaux de ce document", "pick_table": "Ouvrir le tableau", "add_shelf": "Ajouter les cellules choisies", "entity": "Entité", "metric": "Nom de la mesure (facultatif, indique votre propre lecture)", "measure": "Stock ou flux (facultatif)", "flow": "Flux sur une période", "balance": "Solde à une date", "basis_lbl": "Base comptable (facultatif)", "label": "Ligne", "headers": "Colonne", "unit": "Unité", "period": "Période", "row_note": "La devise, l'échelle et la période d'une cellule viennent du tableau lui-même ; ce que vous indiquez ici est présenté comme votre propre lecture.", "src_list": "Documents cités par ce projet", "src_none": "Aucun document cité. Ajoutez une question au projet, ou ouvrez un document par son identifiant.", "search": "Rechercher dans ces documents", "search_btn": "Rechercher", "search_note": "Un résultat indique où regarder. Ce n'est ni un chiffre vérifié, ni un fait accepté.",
            "r_title": "Comparer les sources", "r_lead": "Jusqu'à quatre observations côte à côte. Une valeur manquante reste manquante et n'est pas assimilée à une autre valeur manquante.", "r_pick": "Choisir jusqu'à quatre", "r_compare": "Comparer", "no_sel": "Cochez des observations à comparer.", "dims": "Comparaison", "pairs": "Comparaison de chaque paire", "pair": "Paire", "state_": "Résultat", "why": "Pourquoi", "next": "Que faire", "not_stated": "non indiqué", "action": "Action provisoire", "op": "Calcul", "op_none": "Aucun calcul", "op_rescale": "Ramener à une échelle commune", "op_negate": "Appliquer une convention de signe documentée", "scale": "Échelle cible", "conv_text": "Convention, citée d'un document", "conv_doc": "La citation se trouve dans le document", "explain_k": "Type de convention", "preview": "Aperçu", "preview_h": "Aperçu : rien n'est encore enregistré", "save": "Enregistrer comme provisoire", "cancel": "Annuler", "stale": "Cet aperçu ne correspond plus à ses données. Rien n'a été enregistré ; vérifiez le nouvel aperçu.", "result_amt": "Résultat", "lineage": "Comment il a été obtenu", "keep_selection": "Votre sélection est conservée.", "saved_drafts": "Brouillons enregistrés", "note": "Note provisoire", "op_refused": {"NOT_COMPARABLE": "Calcul refusé : ces observations ne désignent pas la même quantité ; une échelle commune masquerait la différence.", "NEEDS_TWO_VALUES": "Calcul refusé : sélectionnez au moins deux valeurs indiquées.", "SCALE_NOT_EXACT": "Calcul refusé : le changement d'échelle ne serait pas exact.", "CHOOSE_ONE_SELECTED_VALUE": "Calcul refusé : choisissez l'une des valeurs sélectionnées.", "CONVENTION_NOT_LOCATED": "Calcul refusé : la convention citée n'a pas été trouvée dans ce document."}, "reopened": "Brouillon enregistré", "pin_ok": "Les données se lisent toujours comme à l'enregistrement", "pin_bad": "Une donnée ne se lit plus comme à l'enregistrement", "newer": "Une version plus récente d'un document existe. Votre brouillon est inchangé.", "propose_new": "Commencer un nouveau brouillon sur cette version", "field": "Champ non résolu", "document": "Document nécessaire", "explanation": "Explication", "available": "Disponible depuis",
            "st": {"SAME_OBSERVATION": "La même cellule", "LOCATOR_CONFLICT": "Lectures contradictoires d'une cellule", "SAME_AMOUNT": "Même quantité, même montant", "SCALE_EQUIVALENT": "Même montant après un changement d'échelle exact", "ROUNDING_COMPATIBLE": "Compatible compte tenu des arrondis", "CONFLICT": "Montants différents pour la même quantité", "DIFFERENT_SCOPE": "Pas la même quantité", "INSUFFICIENT_INFORMATION": "Impossible à comparer pour l'instant", "COMPARABLE": "comparable", "NOT_COMPARABLE": "non comparable"},
            "acts": {"RETAIN_ALTERNATIVES": "Conserver les variantes", "EXPLAIN_CONVENTION": "Expliquer une convention documentée", "PROPOSE_BRIDGE": "Proposer un pont entre périodes", "SOURCE_QUESTION": "Noter une question documentaire"}}}


def x(k, lang):
    return X["fr" if lang == "fr" else "en"][k]


e = K.esc


def num(v, lang):
    """Display only; the stored value stays a plain Decimal string."""
    if v is None:
        return x("not_stated", lang)
    try:
        d = Decimal(str(v))
    except Exception:
        return str(v)
    s_ = format(d.normalize() if d == d.to_integral_value() else d, "f"); neg = s_.startswith("-"); s_ = s_.lstrip("-")
    ip, _, fp = s_.partition(".")
    gr = ""
    while len(ip) > 3:
        gr = ((" " if lang == "fr" else ",") + ip[-3:]) + gr; ip = ip[:-3]
    return ("−" if neg else "") + ip + gr + (("," if lang == "fr" else ".") + fp if fp else "")


REFUSALS_FR = {"PROJECT_INPUT": "Saisie du projet non valide : le nom, la question et la date doivent être renseignés correctement. Rien n'a été enregistré.", "PROJECT_MEMBER": "Cette référence n'est pas valide. Le projet est inchangé.", "PROJECT_MEMBER_DUPLICATE": "Cette référence est déjà dans le projet. Le projet est inchangé.", "PROJECT_LIMIT": "La limite du projet est atteinte. Rien n'a été ajouté et le projet est inchangé.", "PROJECT_UNKNOWN": "Projet inconnu.", "OBSERVATION_ID": "Cette sélection de cellules n’est pas valide. Rien n’a été ajouté.", "SOURCE_UNAVAILABLE": "Cette cellule ne peut pas être lue. Le projet est inchangé.", "RECON_LIMIT": "Choisissez au plus quatre observations.", "RECON_ACTION": "Action inconnue. Rien n'a été enregistré.", "RECON_SELECT": "Sélectionnez au moins une observation.", "RECON_OPERATION": "Ce calcul est refusé. Rien n'a été enregistré.", "PREVIEW_STALE": "Cet aperçu ne correspond plus à ses données. Rien n'a été enregistré ; vérifiez le nouvel aperçu avant d'enregistrer.", "BRIDGE_INPUT": "Un pont prend exactement deux observations.", "BRIDGE_REFUSED": "Ce pont est refusé. Rien n'a été enregistré.", "CALENDAR_INPUT": "Saisie du calendrier non valide. Rien n'a été enregistré.", "CALENDAR_LIMIT": "La limite du calendrier est dépassée (36 mois, 200 événements). Rien n'a été enregistré.", "FX_UNAVAILABLE": "Ce montant est dans une autre devise et aucun taux daté ni sa source ne sont indiqués. Rien n'est converti ni enregistré.", "TRANSFER_NOT_PERMITTED": "Ce compte réservé n'a pas de voie de libération vers ce compte. Rien n'a été enregistré.", "FRONTIER_INPUT": "Saisie non valide : indiquez des valeurs exactes et une condition. Rien n'a été lancé.", "FRONTIER_LIMIT": "La limite d'évaluations est dépassée. Rien n'a été lancé.", "FRONTIER_POINT": "Ce point testé n'existe pas.", "FRONTIER_REPLAY": "Ce point n'a pas été reproduit ; rien n'a été enregistré.", "WORKPLAN_INPUT": "Cette demande sur le plan de travail n’est pas valide. Rien n’a été ajouté ni modifié.", "WORKPLAN_LIMIT": "La limite de la liste est atteinte. Rien n'a été ajouté.", "WORKPLAN_ALT": "Une variante désigne un élément absent du calendrier.", "BATCH_LIMIT": "La limite du lot est dépassée.", "BATCH_SELECT": "Une ligne sélectionnée est inconnue.", "BATCH_INCONSISTENT": "Cette sélection n'est pas cohérente. Rien n'a été enregistré ; choisissez un sous-ensemble compatible et prévisualisez-le.", "CONFLICT_INPUT": "Cette explication de conflit ne peut pas être enregistrée. Rien n’a été enregistré.", "WB_MAPPING": "Cette correspondance entre le classeur et le calendrier n’est pas valide. Rien n’a été exporté.", "WB_RETURN": "Ce classeur ne peut pas servir de scénario. Rien n'a été enregistré.", "TEMPLATE_INPUT": "Ce modèle n'est pas un JSON valide. Rien n'a été enregistré.", "TEMPLATE_REFUSED": "Ce modèle contient des champs interdits. Rien n'a été enregistré.", "WORKBOOK_TYPE": "Seuls les fichiers .xlsx sont lus.", "MACROS_REFUSED": "Ce fichier contient des macros : il n'est ni ouvert ni exécuté.", "EXTERNAL_LINKS": "Ce fichier contient des liens externes : ils ne sont pas suivis.", "DESK": "Nom de fichier non autorisé.", "CALC_PRECISION": "Un montant de ce calcul (par exemple un coupon ou une conversion de devise) n'a pas de décimale finie : selon le contrat exact du calendrier rien n'est arrondi, donc aucune réponse n'est donnée."}


def refusal(exc, lang):
    """A refusal in the page's language, without its internal code. A specific detail, where one exists, stays in the technical wording."""
    code = getattr(exc, "code", None); text = str(exc)
    if code and text.startswith(f"{code}: "):
        text = text[len(code) + 2:]
    if lang == "fr" and code in REFUSALS_FR:
        return REFUSALS_FR[code]
    if lang == "fr":                                                               # R03-39 T7: French meaning by code (shared table), never the English text alone
        return K.refusal_plain(exc, lang)
    return K.refusal_line(exc, lang, en_text=text)                                 # R03-40 wb: and the next action where the message lacks one


LABELS = {"kinds": {"en": {"QUESTION": "Question", "BOARD": "Comparison board", "SCENARIO": "Scenario", "SOURCE_REQUEST": "Source request", "BRIEF": "Brief", "RECON": "Reconciliation", "BRIDGE": "Period bridge", "SCHEDULE": "Payment calendar", "FRONTIER": "Exploration", "ETF": "Fund", "COMPANY": "Company", "WORKPLAN": "Source questions", "WB_RETURN": "Workbook"},
                    "fr": {"QUESTION": "Question", "BOARD": "Tableau comparatif", "SCENARIO": "Scénario", "SOURCE_REQUEST": "Demande de source", "BRIEF": "Note", "RECON": "Rapprochement", "BRIDGE": "Pont entre périodes", "SCHEDULE": "Calendrier de paiements", "FRONTIER": "Exploration", "ETF": "Fonds", "COMPANY": "Société", "WORKPLAN": "Questions documentaires", "WB_RETURN": "Classeur"}},
          "basis": {"en": {"HOLDINGS": "Reported holding", "SWAP_REFERENCE_EXPOSURE": "Swap reference exposure, not a holding", "SPONSOR_LOOK_THROUGH": "Sponsor look-through"}, "fr": {"HOLDINGS": "Position déclarée", "SWAP_REFERENCE_EXPOSURE": "Exposition de référence par swap, pas une position", "SPONSOR_LOOK_THROUGH": "Transparence du promoteur"}},
          "link": {"en": {"OBSERVED": "Seen in this snapshot", "NOT_HELD_IN_SNAPSHOT": "Not held in this snapshot", "NOT_SHOWN_IN_PARTIAL_SNAPSHOT": "Not among the positions shown (partial snapshot): holding unknown", "NO_HOLDINGS": "No dated holdings", "NOT_A_HOLDING": "Not a holding", "ISSUER_NOT_IDENTIFIED": "Issuer not identified"}, "fr": {"OBSERVED": "Vu à cette date", "NOT_HELD_IN_SNAPSHOT": "Non détenu à cette date", "NOT_SHOWN_IN_PARTIAL_SNAPSHOT": "Absent des positions indiquées (instantané partiel)\u00a0: détention inconnue", "NO_HOLDINGS": "Aucune position datée", "NOT_A_HOLDING": "Pas une position", "ISSUER_NOT_IDENTIFIED": "Émetteur non identifié"}},
          "read": {"en": {"OK": "Read at its pin", "SOURCE_MISSING": "Source file missing", "LOCATOR_MISSING": "Cell no longer found", "CHANGED_SINCE_ADDED": "Changed since added"}, "fr": {"OK": "Lu à son emplacement", "SOURCE_MISSING": "Fichier source manquant", "LOCATOR_MISSING": "Cellule introuvable", "CHANGED_SINCE_ADDED": "Modifié depuis l'ajout"}}}


def weight_cell(r, lang) -> str:
    """R03-49 wr (R0349-WR-LT-ROUNDED-01): a line published at 0.00 % is a listed position below half a unit of the last decimal (or zero), never 'not held'."""
    if r.get("weight") is None:
        return x("not_stated", lang)
    if r.get("weight_state") == "LISTED_ROUNDED_TO_ZERO":
        b = num(r.get("weight_upper_bound"), lang)
        return (f"listé à {num(r['weight'], lang)}\u00a0% (arrondi\u00a0: moins de {b}\u00a0%, ou nul)" if lang == "fr"
                else f"listed at {num(r['weight'], lang)} % (rounded: below {b} %, or zero)")
    return num(r["weight"], lang)


def lab(group, key, lang):
    return LABELS[group]["fr" if lang == "fr" else "en"].get(key, key)


def q1(q, k, d=""):
    v = q.get(k)
    return (v[0] if isinstance(v, list) and v else (v if isinstance(v, str) else d))


def hid(n, v):
    return f'<input type="hidden" name="{e(n)}" value="{K.esc_exact(v)}">'


def fm(action, lang, body, csrf, *, button=None, cls="", method="post"):
    btn = f'<button{" class=sec" if cls == "sec" else ""}>{e(button)}</button>' if button else ""
    if method == "get":
        return f'<form method="get" action="{e(action)}">{hid("lang", lang)}{body}{btn}</form>'
    if method == "prg":                                                          # R03-52 xp (XP-GETFORM-PRG-01): typed values, read-only page
        return f'{K.prg_open(action, lang, csrf)}{body}{btn}</form>'
    return f'<form method="post" action="{e(K.href(action, lang, {}))}">{hid("csrf", csrf)}{body}{btn}</form>'


def tech(lang, body):
    return f'<details><summary>{e(x("tech", lang))}</summary>{body}</details>'


def L(path, lang, **p):
    return K.href(path, lang, {k: v for k, v in p.items() if v not in (None, "")})


def a(path, lang, text, **p):
    return f'<a href="{e(L(path, lang, **p))}">{e(text)}</a>'


def badge(lang, kind="draft"):
    return f'<span class="tag">{e({"draft": ("draft", "provisoire"), "fict": ("fictional", "fictif"), "unresolved": ("unresolved", "non résolu"), "located": ("source located", "source localisée"), "arith": ("arithmetic reproduced", "calcul reproduit"), "owner": ("not owner-reviewed", "non revu par vous")}[kind]["fr" == lang])}</span>'


def shell(lang, title, body, q, *, flash=None):
    return K.shell(lang, title, "projects", f'<p class="banner">{e(x("not_a_decision", lang))}</p>' + body, q, flash=flash)


def _pid(desk, q):
    rec = P.get(desk, q1(q, "pid"), int(q1(q, "prev")) if q1(q, "prev").isdecimal() else None)
    return rec


def _toollinks(lang, pid):
    items = [("/project/funding", "t_fund"), ("/project/revisions", "t_rev"), ("/project/sensitivity", "t_sens"), ("/project/etf", "t_etf"), ("/project/etfcmp", "t_etfcmp"), ("/project/holdings", "t_hold"), ("/project/events", "t_events"), ("/project/coverage", "t_cov"), ("/project/wbfund", "t_wbf"), ("/project/fork", "t_fork"), ("/project/financing", "t_fin"), ("/project/sources", "t_sources"), ("/project/recon", "t_recon"), ("/project/bridge", "t_bridge"), ("/project/calendar", "t_cal"), ("/project/explore", "t_explore"), ("/project/plan", "t_plan"), ("/project/batch", "t_batch"), ("/project/conflicts", "t_conf"), ("/project/workbook", "t_wb"), ("/project/checkpoints", "t_ck"), ("/project/package", "t_pkg"), ("/project/report", "t_rep"), ("/project/export", "t_exp")]
    review = f'<li>{a("/project/content", lang, "Revue du contenu" if lang == "fr" else "Content review", pid=pid)}</li>'      # R03-37 W03
    return "<ul class=c>" + "".join(f'<li>{a(p, lang, x(k, lang), pid=pid)}</li>' for p, k in items) + review + "</ul>"


def _back(lang, pid):
    return f'<p>{a("/project", lang, x("back", lang), pid=pid)}</p>'


def _isolated_note(desk, lang):
    from v9.delta import prep as PRP
    if PRP.status(desk.root, purpose="page"):                                    # R03-23: real-issuer drafts, not fictional practice data
        return PRP.banner_html(lang)
    return f'<p class="mut">{e(x("fictional_ws", lang))}</p>' if R.is_isolated(desk.root) else ""


# ---------------------------------------------------------------- list and home
INTERRUPTED = {"en": "The last save to this workspace’s research history was interrupted: its final {n} bytes are not a whole record, so they are not shown here and are not counted as a project. Nothing was deleted. The next save keeps those bytes aside in a separate file beside the history and continues. If you expected a project that is not listed, put review/research.jsonl back from a copy or backup of this workspace before saving anything.",
               "fr": "Le dernier enregistrement dans l’historique de recherche de cet espace a été interrompu : ses {n} derniers octets ne forment pas un enregistrement complet ; ils ne sont donc ni affichés ici ni comptés comme un projet. Rien n’a été supprimé. Le prochain enregistrement met ces octets de côté dans un fichier distinct à côté de l’historique, puis continue. Si un projet attendu n’est pas listé, remettez review/research.jsonl en place depuis une copie ou une sauvegarde de cet espace avant d’enregistrer quoi que ce soit."}


def _interrupted_note(desk, lang) -> str:
    """R03-48 wj (R0348-WJ-TORN-01, order s28): a research history whose last save was cut off showed the project list (or "No projects yet.")
    with no word about it; the store already detects the torn tail (ResearchStore.interrupted_tail) and keeps it aside on the next save.
    Display only: nothing is read as a record, moved or written here."""
    cut = R.ResearchStore(desk.root).interrupted_tail()
    return f'<p class="flash" role="status" data-interrupted-save="{int(cut["bytes"])}">{e(INTERRUPTED["fr" if lang == "fr" else "en"].format(n=int(cut["bytes"])))}</p>' if cut else ""


OPS = {"en": "Operations: what ran, what stopped, and how to continue without duplicate work",
       "fr": "Opérations\u00a0: ce qui a tourné, ce qui s’est arrêté, et comment continuer sans créer de doublon"}


def _ops_link(lang) -> str:
    """R03-51 xj (R0351-XJ-OPSLINK-01): /operations answered but no page linked to it; a customer recovering an interrupted batch reaches it here."""
    return f'<p><a href="{e(K.href("/operations", lang, {}))}">{e(OPS["fr" if lang == "fr" else "en"])}</a></p>'


def v_projects(desk, lang, q, csrf, flash=None):
    from v9.delta import project_view2 as P2
    rows = []
    later = sorted(P.later_projects(desk), key=lambda r: r["id"])                 # R03-40 wc: named with its version; its question and members are not read
    for r in sorted(P.current(desk), key=lambda r: r["id"]):
        inc = ((r["body"].get("forked_from") or {}).get("fork_state")) == "IN_PROGRESS"
        rows.append([a("/project", lang, r["name"], pid=r["id"]) + (f' <span class="tag" data-fork="incomplete">{e("bifurcation incomplète" if lang == "fr" else "incomplete fork")}</span>' if inc else ""), e(r["body"]["question"]), e(r["body"].get("cutoff") or x("not_stated", lang)), e(len(r["body"]["members"]))])
    tbl = K.table(x("projects", lang), [x("name", lang), x("question", lang), x("cutoff", lang), x("members", lang)], rows) if rows else f'<p>{e(x("none", lang))}</p>'
    if later:
        from v9.delta.contracts import FORMATS
        fr_ = lang == "fr"; known = ", ".join(FORMATS["research-project"][1])
        tbl += (f'<section data-not-readable="{len(later)}"><h2>{e("Projets que cette version ne peut pas ouvrir" if fr_ else "Projects this version cannot open")}</h2><ul class=c>' + "".join(
            f'<li data-project-state="UNSUPPORTED_VERSION" data-project-id="{e(r["id"])}">' + e(f'{r["id"]} r{r["revision"]} ({r.get("name") or "—"}) — '
            + (f"enregistré au format {r['body'].get('schema')}, une version plus récente que celles que cette version lit ({known}). Rien n’en a été ouvert ni calculé, et il est conservé sans changement. Ouvrez-le avec la version de YUCLAW qui l’a enregistré, ou une plus récente."
               if fr_ else f"saved as {r['body'].get('schema')}, a later version than this build reads ({known}). Nothing was opened or calculated from it, and it is kept unchanged. Open it with the version of YUCLAW that saved it, or a later one."))
            + "</li>" for r in later) + "</ul></section>")
    tbl += f'<p>{a("/project/received", lang, "Vérifier un dossier reçu" if lang == "fr" else "Check a received package")}</p>'
    tmpl = P2.template_options(desk, lang)
    frm = fm("/projects/create", lang, f'<div class="grid"><label>{e(x("name", lang))}<input name="name" required value="{K.esc_exact(q1(q, "name"))}"></label><label>{e(x("cutoff", lang))}<input name="cutoff" value="{K.esc_exact(q1(q, "cutoff"))}"></label></div><label>{e(x("question", lang))}<textarea name="question" required rows="3" style="width:100%">{K.esc_exact(q1(q, "question"))}</textarea></label>{tmpl}', csrf, button=x("create", lang))
    imp = fm("/projects/template/import", lang, f'<div class="grid"><label>{e(P2.x("tpl_name", lang))}<input name="name"></label></div><label>JSON<textarea name="template_json" rows="3" style="width:100%"></textarea></label><p class="mut">{e(P2.x("tpl_note", lang))}</p>', csrf, button=P2.x("tpl_btn", lang), cls="sec")
    return shell(lang, x("projects", lang), f'<p>{e(x("lead", lang))}</p>{_isolated_note(desk, lang)}{_interrupted_note(desk, lang)}{_ops_link(lang)}<section>{tbl}</section><section><h2>{e(x("new", lang))}</h2>{frm}</section><details><summary>{e(P2.x("tpl", lang))}</summary>{imp}</details>', q, flash=flash)


def _result_panel(desk, lang, rec):
    st = R.ResearchStore(desk.root); out = []
    cals = [m for m in rec["body"]["members"] if m["kind"] == "SCHEDULE"]
    if not cals:
        return f'<p>{e(x("cal_none", lang))} {a("/project/calendar", lang, x("open_cal", lang), pid=rec["id"])}</p>'
    for m in cals:
        try:
            c = st.get(m["id"], m.get("rev")); run = PC.run(PC_cal(c)); w_ = run["worst"]; ff = w_["first_failure"]
            s_ = f'<b>{e(c["name"])}</b>: '
            s_ += (f'{e(x("first_fail", lang))}{_frtypo.colon(lang)} {e(ff["label"] or ff["id"])} {e(x("on", lang))} {e(ff["date"])}' + (f', {e(x("short", lang))} {e(num(ff.get("shortfall"), lang))}' if ff.get("shortfall") else "")) if ff else e(x("holds", lang))
            s_ += f'. {e(x("end_arith", lang))}{_frtypo.colon(lang)} {e(num(w_["aggregate_end"], lang))}. {a("/project/calendar", lang, x("open_cal", lang), pid=rec["id"], sc=c["id"], rev=c["revision"])}'
            s_ += FXD.note_html(c["body"], lang, name=c["name"], href=L("/project/calendar", lang, pid=rec["id"], sc=c["id"], rev=c["revision"]))   # R03-42 wa (R0341-FX-01)
            from v9.delta import project_view2 as P2_
            s_ += P2_._cash_kind_html(PC_cal(c), run, lang)                                                                                          # R03-44 yc (order §08)
            out.append(f"<li>{s_}</li>")
        except DeltaRefusal as exc:
            out.append(f'<li class="una">{e(m["id"])}: {e(refusal(exc, lang))}</li>')
    return "<ul class=c>" + "".join(out) + "</ul>"


def _copy(rec):
    import copy
    return copy.deepcopy(rec["body"])


def PC_cal(r):
    return {k: v for k, v in r["body"].items() if k not in ("project", "derived_from")}


def _unresolved(desk, lang, rec):
    from v9.delta import workplan as WP
    items = []
    for m in rec["body"]["members"]:
        s_ = P.member_state(desk, m)
        if s_["state"] == "BROKEN":
            items.append(f'{x("broken", lang)}{_frtypo.colon(lang)} {lab("kinds", m["kind"], lang)} {m["id"]}')
    st = R.ResearchStore(desk.root)
    for m in rec["body"]["members"]:
        if m["kind"] == "SCHEDULE":
            try:
                c = st.get(m["id"], m.get("rev"))
                for u in PC.run(PC_cal(c))["unknown_not_simulated"]:
                    items.append(f'{u["label"]}: {u["prerequisite"]}')
            except DeltaRefusal:
                pass
    for s_ in P.shelf_rows(desk, rec):
        if s_["state"] != "OK":
            items.append(f'{x("doc", lang)} {s_["oid"][:12]}: {lab("read", s_["state"], lang)}')
        elif s_["observation"]["state"] == "DASH_NO_VALUE":
            items.append(f'{s_.get("label")}: {"tiret dans la source, valeur non établie" if lang == "fr" else "a dash in the source, value not established"}')
    return items


def _next_question(desk, lang, rec):
    plans = [m for m in rec["body"]["members"] if m["kind"] == "WORKPLAN"]
    if plans:
        p_ = R.ResearchStore(desk.root).get(plans[-1]["id"])
        t_ = next((t for t in p_["body"]["tasks"] if t["status"] in ("OPEN", "LINKED")), None)
        if t_:
            return f'{t_["field"]} → {t_["document"]}', plans[-1]["id"]
    return None, None


def v_project(desk, lang, q, csrf, flash=None):
    rec = _pid(desk, q); b = rec["body"]; pid = rec["id"]; out = [_isolated_note(desk, lang)]
    if ((b.get("forked_from") or {}).get("fork_state")) == "IN_PROGRESS":
        out.append(f'<p class="flash" role="alert" data-fork="incomplete">{e("Cette bifurcation a été interrompue et n’est pas complète. Terminez-la depuis la page Bifurquer du projet d’origine." if lang == "fr" else "This fork was interrupted and is not complete. Complete it from the Fork page of the original project.")}</p>')
    out.append(f'<section><h2>{e(x("what", lang))}</h2><p><b>{e(b["question"])}</b></p><p class="mut">{e(x("cutoff", lang))}{_frtypo.colon(lang)} {e(b.get("cutoff") or x("not_stated", lang))}. {badge(lang)} </p></section>')
    out.append(f'<section><h2>{e(x("result", lang))}</h2>{_result_panel(desk, lang, rec)}<p class="mut">{e(x("legend", lang))}</p><p>{badge(lang, "draft")} {badge(lang, "unresolved")} {badge(lang, "located")} {badge(lang, "arith")} {badge(lang, "owner")}</p></section>')
    from v9.delta import riskscan_view as RSV
    out.append(RSV.project_panel(desk, lang, rec))                               # R03-43 xr: hidden risks found in what is saved (computed at read time; nothing saved)
    from v9.delta import workflow_view as WFV
    out.append(WFV.section(desk, lang, rec))                                    # R03-37 W07: each step of this project, its unit and contract, and what is not connected
    un = _unresolved(desk, lang, rec)
    out.append(f'<section><h2>{e(x("unresolved", lang))}</h2>' + ("<ul class=c>" + "".join(f"<li>{e(i)}</li>" for i in un) + "</ul>" if un else f'<p class="mut">{e("Aucun élément en suspens dans ce qui est enregistré." if lang == "fr" else "Nothing outstanding among what is recorded.")}</p>') + "</section>")
    nq, plan_id = _next_question(desk, lang, rec)
    out.append(f'<section><h2>{e(x("next_q", lang))}</h2><p>{e(nq) if nq else e("Aucune question ouverte." if lang == "fr" else "No open question yet.")} {a("/project/plan", lang, x("t_plan", lang), pid=pid)}</p></section>')
    out.append(f'<section><h2>{e(x("changed", lang))}</h2>{_since_checkpoint(desk, lang, rec)}</section>')
    out.append(f'<section><h2>{e(x("tools", lang))}</h2>{_toollinks(lang, pid)}</section>')
    mem = []
    for m in b["members"]:
        s_ = P.member_state(desk, m); ok = s_["state"] == "OK"; href = _member_link(lang, pid, m)
        rm = fm("/project/member/remove", lang, hid("pid", pid) + hid("kind", m["kind"]) + hid("id", m["id"]) + hid("rev", m.get("rev") or ""), csrf, button=x("remove", lang), cls="sec")
        mem.append([e(lab("kinds", m["kind"], lang)), (href if ok else e(m["id"])) + (f' <span class="mut">v{e(m.get("rev"))}</span>' if m.get("rev") else ""), e(x("ok", lang)) if ok else f'<span class="una">{e(x("broken", lang))}</span><br>{e(x("repair", lang))}', rm])
    add = fm("/project/member/add", lang, hid("pid", pid) + f'<div class="grid"><label>{e(x("kind", lang))}<select name="kind">' + "".join(f'<option value="{K.esc_exact(k_)}">{e(lab("kinds", k_, lang))}</option>' for k_ in P.MEMBER_KINDS) + f'</select></label><label>{e(x("ref_id", lang))}<input name="id" required></label><label>{e(x("ref_rev", lang))}<input name="rev"></label></div>', csrf, button=x("add", lang))
    out.append(f'<section><h2>{e(x("members", lang))}</h2>' + (K.table(x("members", lang), [x("kind", lang), x("id", lang), x("state", lang), ""], mem, numeric_from=9) if mem else f'<p data-members="0">{e(x("no_members", lang))}</p>') + f'<p class="mut">{e(x("remove_note", lang))}</p>{add}</section>')
    links = P.exposure_rows(desk, rec)
    if any(m["kind"] == "ETF" for m in b["members"]):
        out.append(f'<section><h2>{e(x("etf", lang))}</h2>' + (K.table(x("etf", lang), [x("fund", lang), x("company", lang), x("basis", lang), x("weight", lang), x("snapshot", lang), x("state", lang)], [[e(r["etf"]), e(r["ticker"]), e(lab("basis", r["basis"], lang)), e(weight_cell(r, lang)), e(r["as_of"] or x("not_stated", lang)), e(lab("link", r.get("status"), lang))] for r in links], numeric_from=9) if links else f'<p>{e(x("no_etf", lang))}</p>') + f'<p class="mut">{e(x("not_buy", lang))}</p></section>')
    acts = "".join(f'<li>{"✓ " if a_["done"] else ""}{e(a_["text"])} ' + fm("/project/action", lang, hid("pid", pid) + hid("done", a_["id"]), csrf, button=x("done", lang), cls="sec") + fm("/project/action", lang, hid("pid", pid) + hid("up", a_["id"]), csrf, button=x("up", lang), cls="sec") + "</li>" for a_ in b["actions"])
    out.append(f'<section><h2>{e(x("actions", lang))}</h2><ol>{acts}</ol>' + fm("/project/action", lang, hid("pid", pid) + f'<label>{e(x("action_add", lang))}<input name="add" style="width:100%"></label>', csrf, button=x("add", lang)) + '</section>')
    from v9.delta import project_view2 as P2
    out.append(f'<section><h2>{e(P2.x("tpl_make", lang))}</h2><p class="mut">{e(P2.x("tpl_note", lang))}</p>' + fm("/projects/template/save", lang, hid("pid", pid) + f'<label>{e(P2.x("tpl_name", lang))}<input name="name"></label>', csrf, button=P2.x("tpl_btn", lang), cls="sec") + "</section>")
    out.append(tech(lang, f'<p class="mut">{e(pid)} r{e(rec["revision"])} · {e(rec["record_digest"][:16])}</p>'))
    return shell(lang, rec["name"], "".join(out), q, flash=flash)


def _member_link(lang, pid, m):
    k = m["kind"]; i = m["id"]; rev = m.get("rev"); tx = m.get("label") or i
    if k == "SCHEDULE":
        return a("/project/calendar", lang, tx, pid=pid, sc=i, rev=rev)
    if k == "BRIDGE":
        return a("/project/bridge", lang, tx, pid=pid, rec=i)
    if k == "RECON":
        return a("/project/recon", lang, tx, pid=pid, rec=i)
    if k == "FRONTIER":
        return a("/project/explore", lang, tx, pid=pid, fr=i)
    if k == "WORKPLAN":
        return a("/project/plan", lang, tx, pid=pid)
    if k == "QUESTION":
        return a("/thesis", lang, tx, company=i.split("-")[0], tid=i, v=rev)
    if k == "ETF":
        return a("/canada/etf", lang, tx, t=i)
    if k == "COMPANY":
        return a("/canada/company", lang, tx, company=i)
    if k == "WB_RETURN":
        return a("/project/workbook", lang, tx, pid=pid)
    return e(tx)


def _since_checkpoint(desk, lang, rec):
    cks = rec["body"].get("checkpoints") or []
    if not cks:
        return f'<p>{e(x("no_ck", lang))} {a("/project/checkpoints", lang, x("t_ck", lang), pid=rec["id"])}</p>'
    last = R.ResearchStore(desk.root).get(cks[-1]["id"], cks[-1]["rev"]); ms = [CK._pin_member(desk, m) for m in rec["body"]["members"]]; cur = {"id": "current", "body": dict(last["body"], members=ms, results=CK.results(desk, ms), notes=rec["body"]["notes"], note=last["body"].get("note"))}; c = CK.compare(desk, last, cur)
    if not c["rows"]:
        return f'<p>{e(x("unchanged", lang))}</p>'
    from v9.delta import project_view2 as P2
    return P2.compare_table(lang, c) + f'<p>{a("/project/checkpoints", lang, x("t_ck", lang), pid=rec["id"])}</p>'


# ---------------------------------------------------------------- sources and shelf
def _project_docs(desk, rec):
    """Documents this project already refers to: cited by its questions, on its shelf, or held by the source index under its pins. Nothing outside the project's records is searched."""
    from v9.delta import thesis_view as TV
    docs = {}
    for m in rec["body"]["members"]:
        if m["kind"] == "QUESTION":
            try:
                r = TV.store_for(desk).get(m["id"], int(m["rev"]) if m.get("rev") else None); case = TV.store_for(desk).case(r["spec"]["case"]["digest"])
                for c in SI.case_citations(case):
                    for sn in (SI.snapshots(desk.root, c["url"]) if c.get("url") else []):
                        docs.setdefault(sn["sha256"], {"url": c["url"], "why": m["id"]})
                from v9.delta import evidence as _E                          # R03-45 zg (ZG-D08): which archived version each citation resolves to
                for r_ in _E.completeness(desk, m["id"], r["version"], _contexts=False)["inputs"]:
                    for d_ in r_["citations"]:
                        sha_ = (d_.get("citation") or {}).get("sha256")
                        if sha_ in docs and f'{m["id"]} v{r["version"]}' not in docs[sha_].setdefault("cited_by", []):
                            docs[sha_]["cited_by"].append(f'{m["id"]} v{r["version"]}')
            except (DeltaRefusal, KeyError, ValueError):
                pass
    for s_ in rec["body"]["shelf"]:
        sha = s_["oid"].split(":")[0]; ev = ((SI.load(desk.root) or {}).get("documents", {}).get(sha) or {}).get("events") or []
        docs.setdefault(sha, {"url": ev[0]["url"] if ev else None, "why": "shelf"})
    st = R.ResearchStore(desk.root)                                           # R03-45 zg (ZG-D02): the project's own saved citations (a funding-plan input
    for kind in ("CITATION_CONTEXT", "CONTEXT_BINDING"):                      # cited from a cell) refer to their document too; the page said "No cited document yet"
        for r_ in st.current(kind):
            b_ = r_.get("body") or {}
            sha = (b_.get("locator") or {}).get("doc_sha256") or (b_.get("citation") or {}).get("sha256")
            if b_.get("project") == rec["id"] and isinstance(sha, str) and len(sha) == 64 and sha not in docs:
                ev = ((SI.load(desk.root) or {}).get("documents", {}).get(sha) or {}).get("events") or []
                docs[sha] = {"url": ev[0]["url"] if ev else None, "why": r_["id"]}
    return docs


SRC_WHY = {"en": ["cited by {q}", "same address, another version (not cited by the project's questions)", "cited by this project's saved citation {q}", "on this project's shelf"],
           "fr": ["cité par {q}", "même adresse, autre version (non citée par les questions du projet)", "cité par la citation enregistrée {q} de ce projet", "sur l’étagère de ce projet"]}


def v_sources(desk, lang, q, csrf, flash=None):
    from v9.delta import project_view2 as P2
    rec = _pid(desk, q); pid = rec["id"]; docs = _project_docs(desk, rec); out = []
    if docs:
        same_url = {u_: n_ for u_, n_ in __import__("collections").Counter(d["url"] for d in docs.values() if d["url"]).items()}
        def why(sha, d):                                                       # R03-45 zg (ZG-D08): versions of one address were listed alike
            if d.get("cited_by"):
                return SRC_WHY["fr" if lang == "fr" else "en"][0].format(q=", ".join(d["cited_by"]))
            W_ = SRC_WHY["fr" if lang == "fr" else "en"]
            if d["why"] == "shelf":
                return W_[3]
            if d["why"].startswith(("CC-", "CB-")):
                return W_[2].format(q=d["why"])
            if same_url.get(d["url"], 0) > 1:
                return W_[1]
            return d["why"]
        order = lambda kv: (kv[1]["url"] or "", not kv[1].get("cited_by"), kv[0])  # noqa: E731
        rows = [[a("/project/doc", lang, (d["url"] or sha)[-60:] + " · " + sha[:12], pid=pid, sha=sha), e(why(sha, d))] for sha, d in sorted(docs.items(), key=order)]
        out.append(K.table(x("src_list", lang), [x("doc", lang), ""], rows, numeric_from=9))
    else:
        out.append(f'<p>{e(x("src_none", lang))}</p>')
    pin = fm("/project/doc", lang, hid("pid", pid) + f'<label>{e("Identifiant du document (SHA-256)" if lang == "fr" else "Document pin (SHA-256)")}<input name="sha" pattern="[0-9a-f]{{64}}" style="width:100%" value="{K.esc_exact(q1(q, "sha"))}"></label>', csrf, button=x("open", lang), method="get")
    out.append(f'<section>{pin}</section>')
    rows = P.shelf_rows(desk, rec)
    if rows:
        out.append(f'<section><h2>{e(x("shelf", lang))}</h2>' + _shelf_table(desk, lang, rec, rows, csrf) + f'<p>{a("/project/recon", lang, x("t_recon", lang), pid=pid)}</p></section>')
    else:
        out.append(f'<p>{e(x("no_shelf", lang))}</p>')
    out.append(P2.search_section(desk, lang, rec, q, docs))
    out.append(_back(lang, pid))
    return shell(lang, x("t_sources", lang), "".join(out), q, flash=flash)


def _shelf_table(desk, lang, rec, rows, csrf):
    body = []
    for r in rows:
        o = r.get("observation") or {}; loc = o.get("source") or {}
        rm = fm("/project/obs/remove", lang, hid("pid", rec["id"]) + hid("oid", r["oid"]), csrf, button=x("remove", lang), cls="sec")
        body.append([e(r["shelf"]["label"] or r.get("label") or r["oid"][:12]), e(num(o.get("value"), lang) if o.get("state") == "VALUE" else (o.get("raw") or r["state"])), e(_period(o.get("period"), lang)), e(o.get("currency") or x("not_stated", lang)), e(lab("read", r["state"], lang)), rm])
    return K.table(x("shelf", lang), [x("label", lang), x("value", lang), x("period", lang), "CCY", x("state", lang), ""], body, numeric_from=9)


def _period(p, lang):
    i = O.interval(p)
    if i["kind"] == "DURATION":
        return f'{i["start"] or "?"} → {i["end"]}'
    if i["kind"] == "INSTANT":
        return f'{"au" if lang == "fr" else "at"} {i["end"]}'
    if i["kind"] == "DATE_ONLY":
        return f'{"date seule" if lang == "fr" else "date only"}: {i["end"]}'
    return x("not_stated", lang)


def v_doc(desk, lang, q, csrf, flash=None):
    rec = _pid(desk, q); pid = rec["id"]; sha = q1(q, "sha")
    if len(sha) != 64:
        raise DeltaRefusal("OBSERVATION_ID", "choose a document pin")
    opened = SI.open_verified(desk.root, sha)
    if not opened or opened.get("raw") is None:
        exc = DeltaRefusal("SOURCE_MISSING", "that document is not on file; nothing was changed")    # R03-43 xa (F1-02): a typed refusal (R03-39 W02), not a 200
        page = K.refused(shell(lang, x("t_source_doc", lang), K.refusal_html(exc, lang) + f'<p>{e("Document introuvable : rien n’a été modifié." if lang == "fr" else "That document is not on file; nothing was changed.")}</p>{_back(lang, pid)}', q), exc)
        page.status = 404                                                                       # the requested document is not there
        return page
    if opened["raw"].startswith(b"%PDF"):
        return shell(lang, x("t_source_doc", lang), f'<p>{e("Document PDF : aucun chiffre n’est attribué à une colonne. Ouvrez-le depuis la page de la source." if lang == "fr" else "PDF document: no number is assigned to a column. Open it from its source page.")}</p>{_back(lang, pid)}', q)
    doc = TB.extract(opened["raw"]); tables = [t for t in doc["tables"] if t["status"] == "OK" and t["rows"]]; idx = int(q1(q, "t") or (tables[0]["index"] if tables else 0)) if (q1(q, "t") or "").isdecimal() or not q1(q, "t") else 0
    picker = "".join(f'<li>{a("/project/doc", lang, str(x("tbl", lang)) + " " + str(t["index"]) + ": " + str((t["caption"] or "")[:80]), pid=pid, sha=sha, t=t["index"])}</li>' for t in tables[:80])
    t = next((x_ for x_ in tables if x_["index"] == idx), None); body = []
    if t:
        for row in t["rows"]:
            cells = []
            for v in row["values"]:
                if v["parsed"]["state"] in ("VALUE", "DASH_NO_VALUE"):
                    o = P.oid(sha, t["index"], v["row"], v["col"]); u = v.get("unit") or {}
                    lbl = f'<label><input type="checkbox" name="c" value="{K.esc_exact(o)}"> {e(v["parsed"]["raw"])} <span class="mut">{e(" / ".join(v.get("headers") or []))} · {e(u.get("currency") or x("not_stated", lang))} × {e(u.get("scale") or x("not_stated", lang))}</span></label>'
                    if v["parsed"]["state"] == "VALUE":                                  # R03-25: propose a citation from this exact cell (writes nothing)
                        hint = ("Proposer une citation à partir de cette cellule" if lang == "fr" else "Propose a citation from this cell")
                        lbl += f' <a class="cite" data-cite-cell="{t["index"]}:{v["row"]}:{v["col"]}" href="{e(L("/project/cite", lang, pid=pid, sha=sha, t=t["index"], r=v["row"], c=v["col"]))}" aria-label="{K.esc_exact(hint + " : " + str(v["parsed"]["raw"]) + " (" + str(row["label"] or "") + ")")}">{e(hint)}</a>'
                    if (q1(q, "r"), q1(q, "c")) == (str(v["row"]), str(v["col"])) and q1(q, "t") == str(t["index"]):
                        lbl = f'<mark id="cell" tabindex="-1" aria-current="true" data-cited-cell="{t["index"]}:{v["row"]}:{v["col"]}">{lbl}</mark>'
                    cells.append(lbl)
            if cells:
                body.append([e(row["label"]), "".join(cells)])
    tbl = K.table(f'{x("tbl", lang)} {idx}: {(t or {}).get("caption") or ""}', [x("label", lang), x("value", lang)], body, numeric_from=9) if body else ""
    form_ = fm("/project/obs/add", lang, hid("pid", pid) + hid("sha", sha) + hid("t", idx) + tbl + f'<div class="grid"><label>{e(x("entity", lang))}<input name="entity" value="{K.esc_exact(q1(q, "entity"))}"></label><label>{e(x("metric", lang))}<input name="metric" value="{K.esc_exact(q1(q, "metric"))}"></label><label>{e(x("measure", lang))}<select name="measure"><option value=""></option><option value="FLOW">{e(x("flow", lang))}</option><option value="BALANCE">{e(x("balance", lang))}</option></select></label><label>{e(x("basis_lbl", lang))}<input name="basis" value="{K.esc_exact(q1(q, "basis"))}"></label></div><p class="mut">{e(x("row_note", lang))}</p>', csrf, button=x("add_shelf", lang))
    return shell(lang, x("t_source_doc", lang), f'<section><h2>{e(x("tables", lang))}</h2><ul class=c>{picker}</ul>{_not_read(doc, lang)}</section><section>{form_}</section>{_back(lang, pid)}', q, flash=flash)


_NOT_READ = {  # R03-43 xa (F1-01): a table the reader abstained on is listed with its reason; no value is offered from it
    "en": {"h": "Tables not read (no value is offered from them)", "doc": "The document's tables could not be read; no value is offered from it.", "other": "{n} other table(s) hold no numeric row and are not listed.",
           "many": "The document is larger than the reader reads (tables or cells over its limit); no value is offered from it.",
           "SPAN_OVER_LIMIT": "a merged cell spans more rows or columns than the reader supports", "TOO_MANY_COLUMNS": "more columns than the reader supports",
           "NESTED_TABLE": "a table inside a table", "CELL_OUTSIDE_ROW": "a cell outside any row", "UNCLOSED_TABLE": "the table is not closed in the document", "NO_ROWS": "no rows"},
    "fr": {"h": "Tableaux non lus (aucune valeur n’en est proposée)", "doc": "Les tableaux du document n’ont pas pu être lus\u00a0; aucune valeur n’en est proposée.", "other": "{n} autre(s) tableau(x) sans ligne numérique ne sont pas listés.",
           "many": "Le document dépasse ce que le lecteur lit (tableaux ou cellules au-delà de sa limite)\u00a0; aucune valeur n’en est proposée.",
           "SPAN_OVER_LIMIT": "une cellule fusionnée couvre plus de lignes ou de colonnes que le lecteur n’en prend en charge", "TOO_MANY_COLUMNS": "plus de colonnes que le lecteur n’en prend en charge",
           "NESTED_TABLE": "un tableau dans un tableau", "CELL_OUTSIDE_ROW": "une cellule hors de toute ligne", "UNCLOSED_TABLE": "le tableau n’est pas fermé dans le document", "NO_ROWS": "aucune ligne"}}


def _not_read(doc, lang) -> str:
    w_ = _NOT_READ["fr" if lang == "fr" else "en"]
    if doc.get("status") in ("PARSE_ERROR", "TOO_MANY_TABLES", "TOO_MANY_CELLS"):          # the reader stopped: nothing from this document is offered
        return f'<p class="flash" data-tables-not-read="{e(doc["status"])}">{e(w_["many"] if doc["status"] != "PARSE_ERROR" else w_["doc"])}</p>'
    bad = [t for t in doc["tables"] if t["status"] != "OK" and t.get("reason") != "NO_NUMERIC_DATA_ROW"]
    quiet = sum(1 for t in doc["tables"] if t.get("reason") == "NO_NUMERIC_DATA_ROW")
    if not bad:
        return ""
    items = "".join(f'<li data-table-not-read="{e(t.get("reason") or "")}">{e(x("tbl", lang))} {t["index"]}{(": " + e((t.get("caption") or "")[:80])) if t.get("caption") else ""}'
                    f'{" — " + e(w_.get(t.get("reason"), t.get("reason") or ""))}</li>' for t in bad[:80])
    return (f'<h3>{e(w_["h"])}</h3><ul class=c data-tables-not-read="{len(bad)}">{items}</ul>' + (f'<p class="mut">{e(w_["other"].format(n=quiet))}</p>' if quiet else ""))


# ---------------------------------------------------------------- reconciliation editor
_NEXT = {"en": {"MISSING_SCOPE": "Add the missing field from the document, or record a source question.", "CURRENCY_NOT_STATED": "Find where the document states its currency, or record a source question.", "UNIT_NOT_ESTABLISHED": "Find the table's unit statement, or record a source question.", "DASH_NO_VALUE": "A dash is not zero unless the document says so: find its convention or record a source question.", "DIFFERENT_SCOPE": "These are different quantities: compare the right period or measure, or keep them as alternatives.", "CONFLICT": "Open both passages. Explain a documented cause, or keep the alternatives and record a source question.", "LOCATOR_CONFLICT": "One cell cannot hold two values: re-read the document.", "SAME_OBSERVATION": "Nothing to reconcile.", "SAME_AMOUNT": "They agree. Agreement between copies of one document is not independent.", "SCALE_EQUIVALENT": "You can rescale them to a common scale; the original values stay as stated.", "ROUNDING_COMPATIBLE": "Compatible only once rounding is allowed for."},
         "fr": {"MISSING_SCOPE": "Ajoutez le champ manquant à partir du document, ou notez une question documentaire.", "CURRENCY_NOT_STATED": "Trouvez où le document indique sa devise, ou notez une question documentaire.", "UNIT_NOT_ESTABLISHED": "Trouvez l'unité indiquée par le tableau, ou notez une question documentaire.", "DASH_NO_VALUE": "Un tiret n'est pas un zéro sauf si le document le dit : trouvez sa convention ou notez une question documentaire.", "DIFFERENT_SCOPE": "Ce sont des quantités différentes : comparez la bonne période ou la bonne mesure, ou conservez-les comme variantes.", "CONFLICT": "Ouvrez les deux passages. Expliquez une cause documentée, ou conservez les variantes et notez une question documentaire.", "LOCATOR_CONFLICT": "Une cellule ne peut contenir deux valeurs : relisez le document.", "SAME_OBSERVATION": "Rien à rapprocher.", "SAME_AMOUNT": "Elles concordent. La concordance entre des copies d'un même document n'est pas indépendante.", "SCALE_EQUIVALENT": "Vous pouvez les ramener à une échelle commune ; les valeurs d'origine restent telles quelles.", "ROUNDING_COMPATIBLE": "Compatible seulement en tenant compte des arrondis."}}


def _why(r, lang):
    bits = []
    for d in r.get("differences") or []:
        bits.append(f'{d["field"]}: {d.get("a")} / {d.get("b")}')
    if r.get("missing"):
        bits.append(("Manquant\u00a0: " if lang == "fr" else "Missing: ") + ", ".join(r["missing"]))
    if r.get("reason") and not r.get("missing"):
        bits.append(str(r["reason"]))
    return "; ".join(bits) or "—"


def _sel(q):
    v = q.get("sel")
    if isinstance(v, list):
        return ",".join(x_ for x_ in v if x_)
    return v or ""


def v_recon(desk, lang, q, csrf, flash=None):
    rec = _pid(desk, q); pid = rec["id"]; sel = _sel(q); q = dict(q, sel=[sel]) if sel else q; out = []
    if q1(q, "rec"):
        return _v_recon_saved(desk, lang, q, rec, csrf, flash)
    rows = P.shelf_rows(desk, rec); tid = q1(q, "tid"); entity = None
    cand = []
    if tid:
        try:
            from v9.delta import thesis_view as TV
            entity = TV.store_for(desk).get(tid)["spec"]["entity"]; cand = RC.candidates(desk, tid, int(q1(q, "v")) if q1(q, "v").isdecimal() else None)
        except (DeltaRefusal, KeyError, ValueError) as exc:
            out.append(f'<p class="flash">{e(refusal(exc, lang))}</p>')
    selected = RC.selection(sel) if sel else []
    opts = []
    for r in rows:
        o = r.get("observation") or {}; on = r["oid"] in selected
        opts.append(f'<label><input type="checkbox" name="sel" value="{K.esc_exact(r["oid"])}"{" checked" if on else ""}> {e(r.get("label") or r["shelf"]["label"])} · {e(o.get("raw"))} · {e(_period(o.get("period"), lang))}</label>')
    for c in cand:
        on = c["oid"] in selected
        g = P.observe(desk, c["oid"], {"entity": entity})
        if g["state"] == "OK":
            opts.append(f'<label><input type="checkbox" name="sel" value="{K.esc_exact(c["oid"])}"{" checked" if on else ""}> {e(c.get("input") or "")} · {e(g["label"])} · {e(g["observation"]["raw"])} · {e(_period(g["observation"]["period"], lang))}</label>')
    frm = hid("pid", pid) + (hid("tid", tid) if tid else "") + (hid("v", q1(q, "v")) if q1(q, "v") else "") + f'<fieldset><legend>{e(x("r_pick", lang))}</legend>{"".join(opts) or e(x("no_shelf", lang))}</fieldset>'
    out.append(f'<p>{e(x("r_lead", lang))}</p>' + fm("/project/recon", lang, frm, csrf, button=x("r_compare", lang), method="prg"))
    if not selected:
        out.append(f'<p class="mut">{e(x("no_sel", lang))}</p>')
    else:
        read = RC.read_all(desk, rec, selected, entity=entity)
        out.append(_compare_html(desk, lang, read))
        pv_id = _action_html(desk, lang, q, rec, sel, selected, entity, out, csrf, tid)
    drafts = [r for r in R.ResearchStore(desk.root).current("RECONCILIATION") if r["body"]["project"] == pid]
    if drafts:
        out.append(f'<section><h2>{e(x("saved_drafts", lang))}</h2><ul class=c>' + "".join(f'<li>{a("/project/recon", lang, r["name"] or r["id"], pid=pid, rec=r["id"])} · {e(x("acts", lang)[r["body"]["action"]])}</li>' for r in drafts) + "</ul></section>")
    out.append(_back(lang, pid))
    return shell(lang, x("r_title", lang), "".join(out), q, flash=flash)


def _compare_html(desk, lang, read):
    dims = []
    def row(label, fn):
        dims.append([e(label)] + [fn(r) for r in read])
    def nv(v):
        return e(v) if v not in (None, "") else f'<span class="una">{e(x("not_stated", lang))}</span>'
    row(x("doc", lang), lambda r: (f'<a href="{e(SV.href(lang, r.get("url"), r.get("label"), sha=r["sha"]))}">{e((r.get("url") or r["sha"])[-48:])}</a>' if r["state"] == "OK" and r.get("url") else e(r["state"])))
    row(x("where", lang), lambda r: nv(f'{(r.get("label") or "")} · {" / ".join(r.get("headers") or [])}'))
    o = lambda r: r.get("observation") or {}
    row(x("value", lang) + (" (source)" ), lambda r: nv(o(r).get("raw")))
    row(x("entity", lang), lambda r: nv(o(r).get("entity")))
    row("Measure" if lang == "en" else "Mesure", lambda r: nv(o(r).get("metric")))
    row("Stock / flow" if lang == "en" else "Stock / flux", lambda r: nv({"FLOW": x("flow", lang), "BALANCE": x("balance", lang)}.get(o(r).get("measure"))))
    row("Sign" if lang == "en" else "Signe", lambda r: nv(("−" if (o(r).get("value") or "").startswith("-") else "+") if o(r).get("state") == "VALUE" else None))
    row("Currency" if lang == "en" else "Devise", lambda r: nv(o(r).get("currency")))
    row("Scale" if lang == "en" else "Échelle", lambda r: nv(o(r).get("scale")))
    row("Period type" if lang == "en" else "Type de période", lambda r: nv(O.interval(o(r).get("period"))["kind"]))
    row("Start" if lang == "en" else "Début", lambda r: nv(O.interval(o(r).get("period"))["start"]))
    row("End" if lang == "en" else "Fin", lambda r: nv(O.interval(o(r).get("period"))["end"]))
    row(x("available", lang), lambda r: nv(r.get("published_at") or r.get("retrieved_at")))
    head = [x("dims", lang)] + [f'{i + 1}' for i in range(len(read))]
    tbl = K.table(x("dims", lang), head, dims, numeric_from=9)
    cmp_ = RC.compare(read); pr = []
    for p in cmp_["pairs"]:
        r = p["result"]; k = r["state"] if r["state"] not in ("INSUFFICIENT_INFORMATION",) else (r.get("reason") or "MISSING_SCOPE")
        pr.append([e(_nm(read, p["a"]) + " / " + _nm(read, p["b"])), e(x("st", lang).get(r["state"], r["state"])), e(_why(r, lang)), e(_NEXT["fr" if lang == "fr" else "en"].get(k, _NEXT["fr" if lang == "fr" else "en"].get(r["state"], "")))])
    ptbl = K.table(x("pairs", lang), [x("pair", lang), x("state_", lang), x("why", lang), x("next", lang)], pr, numeric_from=9) if pr else ""
    miss = [r for r in read if r["state"] != "OK"]
    return f'<section><h2>{e(x("dims", lang))}</h2>{tbl}{ptbl}' + "".join(f'<p class="una">{e(r["oid"][:12])}: {e(r["state"])}</p>' for r in miss) + "</section>"


def _nm(read, oid_):
    i = next((j for j, r in enumerate(read) if r["oid"] == oid_), 0)
    return str(i + 1)


def _spec_from(q):
    return {k: q1(q, k) for k in ("to_scale", "oid", "quote", "quote_sha", "kind", "field", "document", "explanation") if q1(q, k)}


def _action_html(desk, lang, q, rec, sel, selected, entity, out, csrf, tid):
    acts = x("acts", lang); pid = rec["id"]; act = q1(q, "act") or "RETAIN_ALTERNATIVES"; op = q1(q, "op") or "NONE"
    fields = hid("pid", pid) + hid("sel", sel) + hid("pv", "1") + (hid("tid", tid) if tid else "")
    sel_act = "".join(f'<option value="{K.esc_exact(k_)}"{" selected" if k_ == act else ""}>{e(v)}</option>' for k_, v in acts.items())
    sel_op = "".join(f'<option value="{K.esc_exact(k_)}"{" selected" if k_ == op else ""}>{e(x({"NONE": "op_none", "RESCALE": "op_rescale", "NEGATE": "op_negate"}[k_], lang))}</option>' for k_ in RC.OPS)
    scales = "".join(f'<option value="{K.esc_exact(s_)}"{" selected" if s_ == q1(q, "to_scale") else ""}>{e(num(s_, lang))}</option>' for s_ in RC.SCALES)
    choose = "".join(f'<option value="{K.esc_exact(o_)}"{" selected" if o_ == q1(q, "oid") else ""}>{i + 1}</option>' for i, o_ in enumerate(selected)); docs = "".join(f'<option value="{K.esc_exact(o_.split(":")[0])}">{i + 1}</option>' for i, o_ in enumerate(selected)); kinds = "".join(f'<option value="{K.esc_exact(k_)}">{e(k_)}</option>' for k_ in RC.CONV_KINDS)
    fields += f'<fieldset><legend>{e(x("action", lang))}</legend><div class="grid"><label>{e(x("action", lang))}<select name="act">{sel_act}</select></label><label>{e(x("op", lang))}<select name="op">{sel_op}</select></label><label>{e(x("scale", lang))}<select name="to_scale"><option value=""></option>{scales}</select></label><label>{"Observation"}<select name="oid"><option value=""></option>{choose}</select></label><label>{e(x("explain_k", lang))}<select name="kind"><option value=""></option>{kinds}</select></label><label>{e(x("conv_doc", lang))}<select name="quote_sha"><option value=""></option>{docs}</select></label></div><label>{e(x("conv_text", lang))}<input name="quote" style="width:100%" value="{K.esc_exact(q1(q, "quote"))}"></label><div class="grid"><label>{e(x("field", lang))}<input name="field" value="{K.esc_exact(q1(q, "field"))}"></label><label>{e(x("document", lang))}<input name="document" value="{K.esc_exact(q1(q, "document"))}"></label></div><label>{e(x("explanation", lang))}<input name="explanation" style="width:100%" value="{K.esc_exact(q1(q, "explanation"))}"></label></fieldset>'
    out.append("<section>" + fm("/project/recon", lang, fields, csrf, button=x("preview", lang), method="prg") + "</section>")
    if not q1(q, "pv"):
        return None
    try:
        p = RC.preview(desk, rec, selected, act, op, _spec_from(q), entity=entity)
    except DeltaRefusal as exc:
        out.append(f'<p class="flash" role="alert">{e(refusal(exc, lang))} {e(x("keep_selection", lang))}</p>'); return None
    ov = p["operation"]; res = ""
    if ov["state"] == "COMPUTED":
        res = "<ul class=c>" + "".join(f'<li>{e(x("result_amt", lang))}{_frtypo.colon(lang)} <b>{e(num(r_["observation"]["value"], lang))}</b> × {e(num(r_["observation"]["scale"], lang))} {e(r_["observation"].get("currency"))}. {e(x("lineage", lang))}{_frtypo.colon(lang)} {e(r_["lineage"].get("op"))}, {e("depuis" if lang == "fr" else "from")} {e(r_["observation"]["raw"])}.</li>' for r_ in ov["results"]) + "</ul>"
    elif ov["state"] == "REFUSED":
        res = f'<p class="una" role="alert">{e(x("op_refused", lang).get(ov["reason"], ov["reason"]))} {e(x("keep_selection", lang))}</p>'
    body = f'<h2>{e(x("preview_h", lang))}</h2>{res}'
    save = hid("pid", pid) + hid("sel", sel) + hid("act", act) + hid("op", op) + hid("preview_id", p["preview_id"]) + (hid("tid", tid) if tid else "") + "".join(hid(k, v) for k, v in _spec_from(q).items()) + f'<label>{e(x("note", lang))}<input name="note" style="width:100%"></label>'
    canc = f'<a href="{e(L("/project/recon", lang, pid=pid, sel=sel, tid=tid))}">{e(x("cancel", lang))}</a>'
    if ov["state"] != "REFUSED":
        body += fm("/project/recon/save", lang, save, csrf, button=x("save", lang)) + f"<p>{canc}</p>"
    else:
        body += f"<p>{canc}</p>"
    out.append(f"<section>{body}</section>")
    return p["preview_id"]


def _v_recon_saved(desk, lang, q, rec, csrf, flash):
    r = R.ResearchStore(desk.root).get(q1(q, "rec")); b = r["body"]; ro = RC.reopen(desk, r); out = [f'<p>{badge(lang)} {e(x("acts", lang)[b["action"]])}</p>']
    out.append(f'<p class="{"mut" if ro["unchanged"] else "una"}">{e(x("pin_ok" if ro["unchanged"] else "pin_bad", lang))}</p>')
    read = [{"state": i["state"] if i["state"] != "SOURCE_READING_CHANGED" else "OK", "oid": i["oid"], "sha": i["oid"].split(":")[0], "observation": i["observation"], "url": i.get("url"), "label": (i["observation"].get("notes") or {}).get("table_context", {}).get("label"), "headers": (i["observation"].get("notes") or {}).get("table_context", {}).get("headers"), "published_at": i.get("published_at"), "retrieved_at": None} for i in ro["inputs"]]
    out.append(_compare_html(desk, lang, read))
    if b["operation"]["outcome"].get("results"):
        out.append("<ul class=c>" + "".join(f'<li>{e(x("result_amt", lang))}{_frtypo.colon(lang)} <b>{e(num(i_["observation"]["value"], lang))}</b> × {e(num(i_["observation"]["scale"], lang))}.</li>' for i_ in b["operation"]["outcome"]["results"]) + "</ul>")
    if b.get("note"):
        out.append(f'<p>{e(b["note"])}</p>')
    if ro["newer_versions"]:
        n0 = ro["newer_versions"][0]; sel = ",".join(i["oid"] if i["oid"] != n0["oid"] else f'{n0["newer_sha"]}:{":".join(i["oid"].split(":")[1:])}' for i in ro["inputs"])
        out.append(f'<p class="banner">{e(x("newer", lang))} {a("/project/recon", lang, x("propose_new", lang), pid=rec["id"], sel=sel)}</p>')
    out.append(f'<p>{a("/project/recon", lang, x("r_title", lang), pid=rec["id"], sel=",".join(i["oid"] for i in ro["inputs"]))}</p>' + _back(lang, rec["id"]) + tech(lang, f'<p class="mut">{e(r["id"])} r{e(r["revision"])} · {e(b["preview_id"][:16])}</p>'))
    return shell(lang, x("reopened", lang), "".join(out), q, flash=flash)

# R03-43 xl: French typography (’ and U+00A0 before ; : ! ?) of this module's French display tables; keys, codes and stored records unchanged
from v9.delta import frtypo as _frtypo  # noqa: E402
_frtypo.fr_tables(X, LABELS, _NEXT)
_frtypo.fr_values(REFUSALS_FR)
