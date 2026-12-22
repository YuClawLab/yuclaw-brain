"""The evidence page of one question (V10 R03-12 W7/W12): which inputs the answer needs, what each one rests on, and what is still open. Reads only.
Plain words on the page; digests and parser names under technical details. Figures and identifiers are the same in both languages; quotations stay in their original language."""
from __future__ import annotations

import json
import re

from v9.delta import desk as K, evidence as E, source_view as SV, thesis_view as TV
from v9.delta.contracts import DeltaRefusal

X = {"en": {"title": "Evidence for this question", "lead": "What the answer rests on, and what is still open. These are separate things: an original document being on file, the passage being found, the number being read correctly, the calculation repeating, and your own review. Nothing here is decided for you.",
            "decisive": "The inputs that decide the answer", "item": "Input", "value": "Value", "kind": "Kind", "doc": "Original document", "loc": "Passage", "qty": "Number", "review": "Reviewed", "calc": "Calculation", "CALC_OK": "Calculation reproduced on the stated inputs. This does not say the inputs are right.", "CALC_BAD": "The calculation did not reproduce.",
            "sum": "Summary", "req": "Inputs this answer needs", "src": "of which come from a document", "arch": "original document on file", "pin": "tied to one exact version", "locd": "passage found", "qok": "number matches the table", "asm": "assumptions, policy or your own inputs", "open": "still open", "rev": "source reviewed by a person", "own": "accepted by you",
            "open_h": "What is still open", "ask": "Next document question", "prio": "See what to research next", "unassessed": "effect not assessed", "corr_link": "Open the correction proposal", "none_open": "Nothing is open among the inputs recorded here.", "trace": "From the answer back to the documents", "cons": "Result", "chrono_w": "Dates to check: this record cites a document newer than its own information cutoff. The original record is kept as it is; see its correction proposal.", "later": "published after this question's cutoff", "chrono_h": "Later than the cutoff", "attr_h": "A draft explanation of the change from the previous version", "attr_n": "It adds up, but adding up does not show what caused the change.", "tech": "Technical details", "dl": "Download this source ledger (JSON)", "back": "Back to the question", "src_view": "open the passage", "pending": "Your review is pending",
            "kinds": {"SOURCE": "from a document", "ASSUMPTION": "assumption", "POLICY": "condition you chose", "DERIVED": "calculated from other inputs", "CUSTOMER_INPUT": "your own input", "UNKNOWN": "not established", "UNSOURCED": "no document on record"},
            "states": {"HASH_VERIFIED": "on file, matches its record", "SOURCE_FILE_MISSING": "Source file missing", "SOURCE_NOT_ARCHIVED": "not in the archive", "BYTES_DIFFER": "file does not match its record", "SEVERAL_VERSIONS_NONE_SELECTED": "several versions, none chosen", "NO_SOURCE_RECORD": "none on record", "EXACT": "Located", "EXACT_SELECTED": "Located", "NORMALIZED_MATCH": "Located after ignoring line breaks", "LOCATION_UNAVAILABLE": "Not found in the text", "AMBIGUOUS_OCCURRENCES": "appears more than once", "NOT_ATTEMPTED": "not checked", "NOT_ATTEMPTED_UNPINNED": "not checked: no version chosen", "COMPATIBLE": "Located in this table", "COMPATIBLE_PERIOD_NOT_SELECTED": "found in the table; period not selected", "TEXT_VALUE_PRESENT": "appears in the sentence", "TEXT_VALUE_NOT_IN_QUOTE": "not seen in the quotation", "UNIT_NOT_ESTABLISHED": "unit not stated by the table", "NOT_NUMERIC": "not a number", "NOT_CHECKED_NO_DOCUMENT": "not checked", "INCONSISTENT": "does not match", "DASH_CELL_STORED_AS_ZERO": "dash read as zero (an interpretation)", "PARSER_EXTRACTED": "Your review is pending — parser extraction", "MODEL_EXTRACTED": "Your review is pending — model proposal (not a parser result)", "MODEL_VERIFIED": "historical model label: the number appeared once in the text sent; meaning not checked — not a verification", "MODEL_PROPOSAL": "model proposal: quotation located, number printed in it; entity, measure, period, currency and unit unchecked", "NO_LEDGER_FACT": "no review record", "LOCATOR_MISMATCH": "recorded position differs", "DERIVATIVE_CHANGED": "reading method changed", "QUOTE_INCOMPLETE": "quotation incomplete"},
            "gap": {"CURRENCY_MISMATCH": "same digits in another currency", "SIGN_OPPOSITE": "opposite sign in the source; no convention recorded", "PERIOD_NOT_FOUND": "no column for the requested date", "COMPATIBLE_CURRENCY_NOT_STATED": "the document does not state the currency here", "DASH_CELL_STORED_AS_ZERO": "a dash in the source, read as zero; not established", "NO_CITATION_RECORDED": "no document cited", "SOURCE_NOT_ARCHIVED": "original not on file", "SOURCE_FILE_MISSING": "Source file missing", "BYTES_DIFFER": "file does not match its record", "UNIT_NOT_ESTABLISHED": "the table does not state its unit", "TEXT_VALUE_NOT_IN_QUOTE": "number not seen in the quotation; it may be calculated", "NO_SOURCE_RECORD": "no document on record", "UNKNOWN_PREREQUISITE": "not established by any reviewed document", "LOCATION_UNAVAILABLE": "passage not found", "INCONSISTENT": "number does not match", "COMPATIBLE_PERIOD_NOT_SELECTED": "same digits under more than one period", "AMBIGUOUS_OCCURRENCES": "passage appears more than once", "LOCATOR_MISMATCH": "recorded position differs"}},
     "fr": {"title": "Éléments de preuve pour cette question", "lead": "Sur quoi repose la réponse, et ce qui reste ouvert. Ce sont des choses distinctes : le document original conservé, le passage retrouvé, le chiffre correctement lu, le calcul reproduit et votre propre revue. Rien ici n'est décidé à votre place.",
            "decisive": "Les données qui déterminent la réponse", "item": "Donnée", "value": "Valeur", "kind": "Nature", "doc": "Document original", "loc": "Passage", "qty": "Chiffre", "review": "Revue", "calc": "Calcul", "CALC_OK": "Calcul reproduit sur les données indiquées. Cela ne dit pas que les données sont justes.", "CALC_BAD": "Le calcul n'a pas été reproduit.",
            "sum": "Résumé", "req": "Données nécessaires à cette réponse", "src": "dont issues d'un document", "arch": "document original conservé", "pin": "liées à une version exacte", "locd": "passage retrouvé", "qok": "chiffre conforme au tableau", "asm": "hypothèses, conditions ou données saisies", "open": "encore ouvertes", "rev": "source revue par une personne", "own": "acceptées par vous",
            "open_h": "Ce qui reste ouvert", "ask": "Prochaine question documentaire", "prio": "Voir quoi rechercher ensuite", "unassessed": "effet non évalué", "corr_link": "Ouvrir la proposition de correction", "none_open": "Rien n'est ouvert parmi les données enregistrées ici.", "trace": "De la réponse jusqu'aux documents", "cons": "Résultat", "chrono_w": "Dates à vérifier : cet enregistrement cite un document postérieur à sa propre date limite d'information. L'enregistrement d'origine est conservé tel quel ; voir sa proposition de correction.", "later": "publié après la date limite de cette question", "chrono_h": "Postérieur à la date limite", "attr_h": "Une explication provisoire de l'écart avec la version précédente", "attr_n": "Le total concorde, mais cela ne montre pas ce qui a causé l'écart.", "tech": "Détails techniques", "dl": "Télécharger ce registre des sources (JSON)", "back": "Retour à la question", "src_view": "ouvrir le passage", "pending": "Votre revue est en attente",
            "kinds": {"SOURCE": "issue d'un document", "ASSUMPTION": "hypothèse", "POLICY": "condition choisie", "DERIVED": "calculée à partir d'autres données", "CUSTOMER_INPUT": "votre donnée", "UNKNOWN": "non établie", "UNSOURCED": "aucun document enregistré"},
            "states": {"HASH_VERIFIED": "conservé, conforme à son enregistrement", "SOURCE_FILE_MISSING": "Fichier source manquant", "SOURCE_NOT_ARCHIVED": "absent de l'archive", "BYTES_DIFFER": "le fichier ne correspond pas", "SEVERAL_VERSIONS_NONE_SELECTED": "plusieurs versions, aucune choisie", "NO_SOURCE_RECORD": "aucun enregistrement", "EXACT": "Localisé", "EXACT_SELECTED": "Localisé", "NORMALIZED_MATCH": "Localisé en ignorant les sauts de ligne", "LOCATION_UNAVAILABLE": "Introuvable dans le texte", "AMBIGUOUS_OCCURRENCES": "apparaît plusieurs fois", "NOT_ATTEMPTED": "non vérifié", "NOT_ATTEMPTED_UNPINNED": "non vérifié : aucune version choisie", "COMPATIBLE": "Localisé dans ce tableau", "COMPATIBLE_PERIOD_NOT_SELECTED": "dans le tableau ; période non choisie", "TEXT_VALUE_PRESENT": "figure dans la phrase", "TEXT_VALUE_NOT_IN_QUOTE": "absent de la citation", "UNIT_NOT_ESTABLISHED": "unité non indiquée par le tableau", "NOT_NUMERIC": "pas un chiffre", "NOT_CHECKED_NO_DOCUMENT": "non vérifié", "INCONSISTENT": "ne correspond pas", "DASH_CELL_STORED_AS_ZERO": "tiret lu comme zéro (interprétation)", "PARSER_EXTRACTED": "Votre revue est en attente — extraction par analyseur", "MODEL_EXTRACTED": "Votre revue est en attente — proposition du modèle (pas un résultat d’analyseur)", "MODEL_VERIFIED": "libellé historique du modèle : le nombre figurait une fois dans le texte envoyé ; sens non vérifié — pas une vérification", "MODEL_PROPOSAL": "proposition du modèle : citation localisée, nombre imprimé ; entité, mesure, période, devise et unité non vérifiées", "NO_LEDGER_FACT": "aucune revue enregistrée", "LOCATOR_MISMATCH": "position enregistrée différente", "DERIVATIVE_CHANGED": "méthode de lecture modifiée", "QUOTE_INCOMPLETE": "citation incomplète"},
            "gap": {"CURRENCY_MISMATCH": "mêmes chiffres dans une autre devise", "SIGN_OPPOSITE": "signe opposé dans la source ; aucune convention enregistrée", "PERIOD_NOT_FOUND": "aucune colonne pour la date demandée", "COMPATIBLE_CURRENCY_NOT_STATED": "le document n'indique pas la devise ici", "DASH_CELL_STORED_AS_ZERO": "un tiret dans la source, lu comme zéro ; non établi", "NO_CITATION_RECORDED": "aucun document cité", "SOURCE_NOT_ARCHIVED": "original non conservé", "SOURCE_FILE_MISSING": "Fichier source manquant", "BYTES_DIFFER": "le fichier ne correspond pas", "UNIT_NOT_ESTABLISHED": "le tableau n'indique pas son unité", "TEXT_VALUE_NOT_IN_QUOTE": "chiffre absent de la citation ; il peut être calculé", "NO_SOURCE_RECORD": "aucun document enregistré", "UNKNOWN_PREREQUISITE": "non établi par un document revu", "LOCATION_UNAVAILABLE": "passage introuvable", "INCONSISTENT": "le chiffre ne correspond pas", "COMPATIBLE_PERIOD_NOT_SELECTED": "mêmes chiffres sous plusieurs périodes", "AMBIGUOUS_OCCURRENCES": "le passage apparaît plusieurs fois", "LOCATOR_MISMATCH": "position enregistrée différente"}}}

# Quantity states that previously had no plain label and showed their internal code (R03-13 follow-up).
X["en"]["states"].update({"PERIOD_NOT_FOUND": "no column for the requested date", "SIGN_OPPOSITE": "opposite sign in the source; no convention recorded", "CURRENCY_MISMATCH": "same digits in another currency",
                          "COMPATIBLE_CURRENCY_NOT_STATED": "found; the document does not state the currency here", "COMPATIBLE_PERIOD_NOT_STATED": "found; the table does not state a date for it",
                          "COMPATIBLE_UNDER_SIGN_CONVENTION": "matches under a recorded sign convention", "DASH_ZERO_BY_PINNED_CONVENTION": "a dash the document itself defines as zero",
                          "COMPATIBLE_UNDER_TAGGED_SIGN": "shown in parentheses; the filing's own tag on this cell records the stored sign", "DASH_ZERO_BY_ROW_TOTAL": "a dash shown to be zero by the row's own total"})
X["fr"]["states"].update({"PERIOD_NOT_FOUND": "aucune colonne pour la date demandée", "SIGN_OPPOSITE": "signe opposé dans la source ; aucune convention enregistrée", "CURRENCY_MISMATCH": "mêmes chiffres dans une autre devise",
                          "COMPATIBLE_CURRENCY_NOT_STATED": "trouvé ; le document n'indique pas la devise ici", "COMPATIBLE_PERIOD_NOT_STATED": "trouvé ; le tableau n'indique pas de date",
                          "COMPATIBLE_UNDER_SIGN_CONVENTION": "conforme selon une convention de signe enregistrée", "DASH_ZERO_BY_PINNED_CONVENTION": "un tiret que le document définit comme zéro",
                          "COMPATIBLE_UNDER_TAGGED_SIGN": "entre parenthèses ; la balise du dépôt sur cette cellule indique le signe enregistré", "DASH_ZERO_BY_ROW_TOTAL": "un tiret dont le total de la ligne montre qu'il vaut zéro"})
X["en"]["gap"].setdefault("COMPATIBLE_PERIOD_NOT_STATED", "the table does not state a date for this amount")
X["fr"]["gap"].setdefault("COMPATIBLE_PERIOD_NOT_STATED", "le tableau n'indique pas de date pour ce montant")

# R03-13F2: a dash is never zero because a row total adds up; date and currency are checked for every reading, and a contradiction is shown with where it is.
for _l in ("en", "fr"):
    X[_l]["states"].pop("DASH_ZERO_BY_ROW_TOTAL", None)
X["en"]["states"].update({"DASH_SUM_BOUNDED_BY_ROW_TOTAL": "a dash; still unknown (the row total only bounds the dashes together)", "PERIOD_CONFLICT": "the date in the filing contradicts the requested date",
                          "CURRENCY_CONFLICT": "the table and the cell's tag state different currencies", "UNIT_CONFLICT": "the cell's tag is in another kind of unit", "CONCEPT_CONFLICT": "the cell's tag names another measure", "ENTITY_CONFLICT": "the cell's tag belongs to another entity than the one requested"})
X["fr"]["states"].update({"DASH_SUM_BOUNDED_BY_ROW_TOTAL": "un tiret ; toujours inconnu (le total de la ligne ne borne que l'ensemble des tirets)", "PERIOD_CONFLICT": "la date du dépôt contredit la date demandée",
                          "CURRENCY_CONFLICT": "le tableau et la balise de la cellule indiquent des devises différentes", "UNIT_CONFLICT": "la balise de la cellule est dans un autre type d'unité", "CONCEPT_CONFLICT": "la balise de la cellule désigne une autre mesure", "ENTITY_CONFLICT": "la balise de la cellule appartient à une autre entité que celle demandée"})
X["en"]["gap"].update({"DASH_SUM_BOUNDED_BY_ROW_TOTAL": "a dash, still unknown; the row total bounds the dashes together, not each one", "PERIOD_CONFLICT": "the filing dates this cell differently from the requested date",
                       "CURRENCY_CONFLICT": "the table and the cell's own tag state different currencies", "UNIT_CONFLICT": "the cell's tag is in another kind of unit", "CONCEPT_CONFLICT": "the cell's tag names another measure", "ENTITY_CONFLICT": "the cell's tag belongs to another entity than the one requested", "ENTITY_NOT_CHECKED": "the entity was not checked: no tag or no explicit mapping establishes it",
                       "PERIOD_NOT_CHECKED": "the date was not checked: the record or the table states none", "QUANTITY_UNRESOLVED": "the number's reading is not settled"})
X["fr"]["gap"].update({"DASH_SUM_BOUNDED_BY_ROW_TOTAL": "un tiret, toujours inconnu ; le total de la ligne borne l'ensemble des tirets, pas chacun", "PERIOD_CONFLICT": "le dépôt date cette cellule autrement que la date demandée",
                       "CURRENCY_CONFLICT": "le tableau et la balise de la cellule indiquent des devises différentes", "UNIT_CONFLICT": "la balise de la cellule est dans un autre type d'unité", "CONCEPT_CONFLICT": "la balise de la cellule désigne une autre mesure", "ENTITY_CONFLICT": "la balise de la cellule appartient à une autre entité que celle demandée", "ENTITY_NOT_CHECKED": "entité non vérifiée : aucune balise ni correspondance explicite ne l'établit",
                       "PERIOD_NOT_CHECKED": "date non vérifiée : l'enregistrement ou le tableau n'en indique aucune", "QUANTITY_UNRESOLVED": "la lecture du chiffre n'est pas établie"})
X["en"]["gap"].update({"MEASURE_CONFLICT": "the source cell is another measure than the one requested", "MEASURE_NOT_CHECKED": "the measure was not checked: the cell states none", "CURRENCY_NOT_CHECKED": "the currency was not checked: the cell states none",
                       "PAYMENT_BUCKET_CONFLICT": "the cell's payment-year bucket differs from the requested one", "PAYMENT_BUCKET_NOT_CHECKED": "the payment bucket was not checked", "CONTEXT_STALE": "the source-context association changed since it was checked; its result is not current",
                       "ENTITY_MAPPING_REQUIRED": "the entity needs an explicit mapping before it can be checked"})
X["fr"]["gap"].update({"MEASURE_CONFLICT": "la cellule source est une autre mesure que celle demandée", "MEASURE_NOT_CHECKED": "mesure non vérifiée : la cellule n'en indique aucune", "CURRENCY_NOT_CHECKED": "devise non vérifiée : la cellule n'en indique aucune",
                       "PAYMENT_BUCKET_CONFLICT": "la tranche d'échéance de la cellule diffère de celle demandée", "PAYMENT_BUCKET_NOT_CHECKED": "tranche d'échéance non vérifiée", "CONTEXT_STALE": "l'association au contexte source a changé depuis la vérification ; son résultat n'est pas actuel",
                       "ENTITY_MAPPING_REQUIRED": "l'entité exige une correspondance explicite avant d'être vérifiée"})
CXT = {"en": {"h": "Source context of cited cells (draft association)", "n": "An association pins the citation's document, its exact cell and the context the question needs. It is a draft check of stated context — not a fact review, not an acceptance, and not independent review.",
              "field": "Field", "state": "Result", "origin": "Where it comes from", "req": "Requested", "bound": "Source states", "mapping": "Entity mapping", "req_origin": "What the question means (entity, period) is your statement", "stale": "Stale: this association changed after the check; the result below is not current and dependent drafts are stale.",
              "SUPPORTED": "supported", "CONFLICT": "conflict", "NOT_CHECKED": "not checked", "MAPPING_REQUIRED": "not checked: needs an explicit mapping", "NOT_REQUESTED": "not requested", "PARTLY_CHECKED": "partly checked", "STALE": "stale", "NO_DOCUMENT": "no document",
              "CELL_TAG": "the cell's own filer tag", "HEADER": "the table's header", "LEAD_IN": "the text directly above the table", "DOCUMENT_CONVENTION": "the document's stated convention", "QUOTATION": "the quotation", "USER_ASSUMPTION": "your assumption", "NOT_STATED": "not stated", "SOURCE": "the same document's cover tags",
              "entity": "entity", "currency": "currency", "measure": "measure", "period": "date or period", "payment_bucket": "payment bucket"},
       "fr": {"h": "Contexte source des cellules citées (association provisoire)", "n": "Une association épingle le document cité, sa cellule exacte et le contexte dont la question a besoin. C'est une vérification provisoire du contexte indiqué — ni une validation de fait, ni une acceptation, ni une revue indépendante.",
              "field": "Champ", "state": "Résultat", "origin": "Provenance", "req": "Demandé", "bound": "Indiqué par la source", "mapping": "Correspondance d'entité", "req_origin": "Ce que la question vise (entité, période) est votre énoncé", "stale": "Périmée : cette association a changé après la vérification ; le résultat ci-dessous n'est pas actuel et les brouillons qui en dépendent sont périmés.",
              "SUPPORTED": "étayé", "CONFLICT": "conflit", "NOT_CHECKED": "non vérifié", "MAPPING_REQUIRED": "non vérifié : correspondance explicite requise", "NOT_REQUESTED": "non demandé", "PARTLY_CHECKED": "partiellement vérifié", "STALE": "périmé", "NO_DOCUMENT": "aucun document",
              "CELL_TAG": "la balise de la cellule", "HEADER": "l'en-tête du tableau", "LEAD_IN": "le texte juste au-dessus du tableau", "DOCUMENT_CONVENTION": "la convention indiquée par le document", "QUOTATION": "la citation", "USER_ASSUMPTION": "votre hypothèse", "NOT_STATED": "non indiqué", "SOURCE": "les balises de couverture du même document",
              "entity": "entité", "currency": "devise", "measure": "mesure", "period": "date ou période", "payment_bucket": "tranche d'échéance"}}


def context_html(c, lang) -> str:
    """R03-15: the typed context result of every associated citation, from evidence.completeness (the same object the gap list, trace and JSON use)."""
    e = K.esc; X_ = CXT["fr" if lang == "fr" else "en"]; items = []
    for r_ in c["inputs"]:
        for d in r_["citations"]:
            for cx in d.get("context_check") or []:
                rows = []
                for f in ("entity", "currency", "measure", "period", "payment_bucket"):
                    fr_ = cx["fields"].get(f) or {}
                    if not fr_:
                        continue
                    org = fr_.get("origin")
                    rows.append([e(X_[f]), f'<span data-ctx-field="{e(f)}" data-ctx-state="{e(fr_.get("state"))}">{e(X_.get(fr_.get("state"), fr_.get("state")))}</span>', e(json.dumps(fr_.get("requested"), ensure_ascii=False) if fr_.get("requested") is not None else "—"), e(json.dumps(fr_.get("bound"), ensure_ascii=False) if fr_.get("bound") is not None else "—"), e(X_.get(org, org or "—"))])
                mp = "; ".join(f'{k} = {v["name"]} ({X_["SOURCE"]})' for k, v in (cx.get("entity_mapping") or {}).items()) or "—"
                items.append(f'<section data-association="{e(cx["association"]["id"])}" data-ctx-state="{e(cx["state"])}"><h3>{e(_label(r_["label"], lang))} · <code>{e(d["citation"].get("fact_id") or "")}</code> — {e(X_.get(cx["state"], cx["state"]))}</h3>'
                             + (f'<p class="flash" role="status">{e(X_["stale"])}</p>' if cx["state"] == "STALE" else "")
                             + K.table(X_["h"], [X_["field"], X_["state"], X_["req"], X_["bound"], X_["origin"]], rows, numeric_from=9)
                             + f'<p class="mut">{e(X_["mapping"])}: {e(mp)} · {e(X_["req_origin"])}.</p><details><summary>{e(x("codes", lang))}</summary><p class="mut"><code>{e(cx["association"]["id"])} v{cx["association"]["rev"]}</code> <code>{e(cx.get("result_digest") or "")}</code> {e(", ".join(cx.get("gaps") or []))}</p></details></section>')
    if not items:
        return ""
    return f'<h2>{e(X_["h"])}</h2><p class="mut">{e(X_["n"])}</p>' + "".join(items)


X["en"].update({"qd_h": "How each number was read", "qd_n": "Only numbers with something to note are listed. Whether a zero is shown, the date and the currency are checked separately.",
                "date_unchecked": "date not checked", "inspect": "To check it yourself: open the source and find table {t}, row “{row}”, under “{hdr}”.", "z_tag": "Zero is explicitly tagged: the filing's own tag on this cell is a fixed zero.",
                "z_doc": "Zero by the document's own statement: “{st}”.", "z_bound": "Still unknown. The row total ({tot}) equals its shown amounts, so the {n} untagged dash(es) add up to between −{b} and +{b} if each figure is rounded; this does not show that any one dash is zero.",
                "z_unk": "Still unknown: the source shows a dash, and nothing in the document says it means zero.", "s_tag": "Sign: shown in parentheses; the filing's own tag on this cell records the stored sign.", "s_conv": "Sign: matches after a recorded sign convention (“{st}”); the source value is unchanged.",
                "s_opp": "Sign: opposite in the source, and no convention is recorded.", "p_ok": "Date: checked against the column or the cell's tag.", "p_nr": "Date: not checked, because the record states no date.", "p_ns": "Date: not checked, because the table states no date for this amount.",
                "p_req": "Date conflict: the requested date is {want}; the filing's tag on this cell (context {ctx}) is dated {got}.", "p_hdr": "Date conflict: the column says “{hdr}”, but the filing's tag on this cell (context {ctx}) is dated {got}.",
                "c_ok": "Currency: {cur}, as requested ({basis}).", "c_ns": "Currency: the document does not state it here; {want} was requested.", "c_mis": "Currency: {want} was requested; the source states {got}.",
                "c_conf": "Currency conflict: the table states {tab} (“{st}”), the filing's tag on this cell says {own}, and {want} was requested. Neither is chosen for you.", "c_mixed": "Currency: the same digits appear in more than one currency for this date.",
                "u_conf": "Unit conflict: {want} was requested; the cell's tag is in {got}.", "k_conf": "Measure conflict: the record names {want}; the cell's tag names {got}.", "codes": "Technical details"})
X["fr"].update({"qd_h": "Comment chaque chiffre a été lu", "qd_n": "Seuls les chiffres qui appellent une remarque sont listés. La présence d'un zéro, la date et la devise sont vérifiées séparément.",
                "date_unchecked": "date non vérifiée", "inspect": "Pour vérifier vous-même : ouvrez la source, tableau {t}, ligne « {row} », sous « {hdr} ».", "z_tag": "Le zéro est balisé explicitement : la balise du dépôt sur cette cellule est un zéro fixe.",
                "z_doc": "Zéro selon la déclaration du document : « {st} ».", "z_bound": "Toujours inconnu. Le total de la ligne ({tot}) égale ses montants affichés, donc les {n} tiret(s) non balisé(s) totalisent entre −{b} et +{b} si chaque chiffre est arrondi ; cela ne montre pas qu'un tiret en particulier vaut zéro.",
                "z_unk": "Toujours inconnu : la source montre un tiret, et rien dans le document ne dit qu'il vaut zéro.", "s_tag": "Signe : entre parenthèses ; la balise du dépôt sur cette cellule indique le signe enregistré.", "s_conv": "Signe : conforme après une convention de signe enregistrée (« {st} ») ; la valeur source est inchangée.",
                "s_opp": "Signe : opposé dans la source, et aucune convention n'est enregistrée.", "p_ok": "Date : vérifiée par la colonne ou la balise de la cellule.", "p_nr": "Date : non vérifiée, car l'enregistrement n'indique aucune date.", "p_ns": "Date : non vérifiée, car le tableau n'indique pas de date pour ce montant.",
                "p_req": "Conflit de date : la date demandée est {want} ; la balise du dépôt sur cette cellule (contexte {ctx}) est datée du {got}.", "p_hdr": "Conflit de date : la colonne indique « {hdr} », mais la balise du dépôt sur cette cellule (contexte {ctx}) est datée du {got}.",
                "c_ok": "Devise : {cur}, comme demandé ({basis}).", "c_ns": "Devise : le document ne l'indique pas ici ; {want} était demandé.", "c_mis": "Devise : {want} était demandé ; la source indique {got}.",
                "c_conf": "Conflit de devise : le tableau indique {tab} (« {st} »), la balise du dépôt sur cette cellule indique {own}, et {want} était demandé. Aucune n'est choisie à votre place.", "c_mixed": "Devise : les mêmes chiffres apparaissent dans plus d'une devise pour cette date.",
                "u_conf": "Conflit d'unité : {want} était demandé ; la balise de la cellule est en {got}.", "k_conf": "Conflit de mesure : l'enregistrement désigne {want} ; la balise de la cellule désigne {got}.", "codes": "Détails techniques"})
BASIS = {"en": {"TABLE": "stated by the table", "CELL_TAG": "from the filing's tag on this cell", "TAGGED_FACT": "from a tagged amount on this date", "DOCUMENT_STATEMENT": "stated by the document", "INLINE_XBRL_UNIT": "the document's tagged amounts use one currency"},
         "fr": {"TABLE": "indiquée par le tableau", "CELL_TAG": "selon la balise du dépôt sur cette cellule", "TAGGED_FACT": "selon un montant balisé à cette date", "DOCUMENT_STATEMENT": "indiquée par le document", "INLINE_XBRL_UNIT": "les montants balisés du document sont dans une seule devise"}}


def _num(v):
    from decimal import Decimal
    try:
        return f"{Decimal(str(v)):,f}".rstrip("0").rstrip(".")
    except Exception:
        return str(v)


def qty_label(q, lang):
    """The Number column: a reading the source supports, for a date nobody checked, says so beside it."""
    s_ = _state(q["state"], lang)
    return s_ + f' ({x("date_unchecked", lang)})' if "PERIOD_NOT_CHECKED" in (q.get("also") or []) and q.get("interpretation_state") is None and q["state"] not in ("COMPATIBLE_PERIOD_NOT_STATED",) else s_


def qty_lines(q, lang) -> list:
    """Plain sentences for one quantity check: what the source shows (zero tagged, stated, or still unknown; the sign), the date, the currency, every contradiction with where it is, and how to look."""
    L = []; it = q.get("interpretation"); sc = q.get("scope") or {}; f = lambda k, **kw: x(k, lang).format(**kw)
    if it is None:
        return L
    sup = q.get("support") or {}
    if it == "ZERO_TAGGED_ON_CELL":
        L.append(f("z_tag"))
    elif it == "ZERO_STATED_BY_DOCUMENT":
        L.append(f("z_doc", st=sup.get("statement") or sup.get("concept") or ""))
    elif it == "DASH_UNKNOWN_SUM_BOUNDED":
        L.append(f("z_bound", tot=_num(sup.get("total")), n=sup.get("unknown_dashes", "?"), b=_num(sup.get("max_rounding_error"))))
    elif it == "DASH_UNKNOWN":
        L.append(f("z_unk"))
    elif it == "SIGN_BY_FILER_TAG":
        L.append(f("s_tag"))
    elif it == "SIGN_BY_RECORDED_CONVENTION":
        L.append(f("s_conv", st=((q.get("transform") or {}).get("convention") or {}).get("statement") or ""))
    elif it == "SIGN_OPPOSITE":
        L.append(f("s_opp"))
    for c in sc.get("period_conflicts") or []:
        cell = c.get("cell") or {}; got = (c.get("tagged") or {}).get("end")
        L.append(f("p_req", want=(c.get("requested") or {}).get("end"), ctx=cell.get("tag_context"), got=got) if c["against"] == "REQUESTED" else f("p_hdr", hdr=c.get("header"), ctx=cell.get("tag_context"), got=got))
    if not sc.get("period_conflicts"):
        L.append(f({"CHECKED": "p_ok", "NOT_REQUESTED": "p_nr", "NOT_STATED": "p_ns"}.get(sc.get("period"), "p_nr")))
    cur = sc.get("currency"); want = sc.get("requested_currency")
    for c in sc.get("currency_conflicts") or []:
        L.append(f("c_conf", tab=c["table_currency"], st=c.get("table_statement") or "", own=c["tag_currency"], want=c["requested"]))
    if cur == "MIXED":
        L.append(f("c_mixed"))
    elif cur == "MISMATCH":
        L.append(f("c_mis", want=want, got=sc.get("found_currency")))
    elif cur == "NOT_STATED":
        L.append(f("c_ns", want=want))
    elif cur == "MATCH":
        h0 = (q.get("cells") or [{}])[0]
        L.append(f("c_ok", cur=want, basis=BASIS["fr" if lang == "fr" else "en"].get(h0.get("currency_basis"), h0.get("currency_basis") or "")))
    for c in sc.get("identity_conflicts") or []:
        L.append(f("u_conf", want=c.get("requested_unit"), got=c.get("tagged_unit")) if c["kind"] == "UNIT_CONFLICT" else f("k_conf", want=c.get("requested_concept"), got=c.get("tagged_concept")))
    for h in (q.get("cells") or [])[:2]:
        L.append(f("inspect", t=h.get("table"), row=h.get("row_label") or h.get("row"), hdr=" / ".join(x_ for x_ in h.get("headers") or [] if x_) or "—"))
    return L


def _qty_tech(q) -> str:
    sc = q.get("scope") or {}; tags = [(h.get("tag") or {}) for h in (q.get("cells") or [])[:2]]
    return json.dumps({"state": q["state"], "interpretation": q.get("interpretation"), "interpretation_state": q.get("interpretation_state"), "also": q.get("also"), "period": sc.get("period"), "currency": sc.get("currency"),
                       "tags": [{k: t.get(k) for k in ("id", "context", "concept", "unit", "period", "format")} for t in tags if t]}, ensure_ascii=False, sort_keys=True)


def x(k, lang):
    return X["fr" if lang == "fr" else "en"][k]


def _state(k, lang):
    return x("states", lang).get(k, k)


def _gap(k, lang):
    return x("gap", lang).get(k, k)


NAMES = {"en": {"operating_cash": "Operating cash before interest", "capex": "Capital spending", "opening_usable_cash": "Starting usable cash", "distributions": "Dividends and buybacks", "option_exercised": "Purchasers' option exercised", "tested threshold": "Minimum cash to keep", "interest_override": "Cash interest", "additional_principal": "Additional principal due"},
         "fr": {"operating_cash": "Trésorerie d'exploitation avant intérêts", "capex": "Investissements", "opening_usable_cash": "Trésorerie utilisable de départ", "distributions": "Dividendes et rachats", "option_exercised": "Option des acheteurs exercée", "tested threshold": "Trésorerie minimale à conserver", "cash interest": "Intérêts payés en trésorerie", "interest_override": "Intérêts payés", "additional_principal": "Principal supplémentaire dû"}}


def _label(v, lang):
    s_ = v.get(lang) or v.get("en") if isinstance(v, dict) else v
    return NAMES["fr" if lang == "fr" else "en"].get(s_, s_) if isinstance(s_, str) else s_


# R03-44 yj (YJ-EVTRACE-01): the trace from the answer to the documents showed a bilingual label as a Python/JSON dict ({'en': …, 'fr': …}),
# input ids in English and the edge type as a code; labels are now shown in the page language, the code stays in data-edge
EDGE = {"en": {"quotes": "quotes", "extracts": "extracts", "normalizes": "normalizes", "derives": "derives", "assumes": "assumes", "computes": "computes", "depends_on": "depends on", "context_checked_by": "context checked by"},
        "fr": {"quotes": "cite", "extracts": "extrait", "normalizes": "normalise", "derives": "dérive", "assumes": "suppose", "computes": "calcule", "depends_on": "dépend de", "context_checked_by": "contexte vérifié par"}}
NODE = {"en": {"CONCLUSION": "Result", "CASE_VERSION": "case", "DOCUMENT": "document", "OBSERVATION": "observation", "CONTEXT_CHECK": "context check", "UNRESOLVED": "unresolved"},
        "fr": {"CONCLUSION": "Résultat", "CASE_VERSION": "dossier", "DOCUMENT": "document", "OBSERVATION": "observation", "CONTEXT_CHECK": "contrôle de contexte", "UNRESOLVED": "non résolu"}}


def _node_txt(n, lang) -> str:
    """One trace node in the page language: an input by its label (bilingual or stored), other nodes by kind and their short identifier."""
    L_ = "fr" if lang == "fr" else "en"; lab = n.get("label")
    if lab is not None and lab != "":
        v = _label(lab, lang)
        return v if isinstance(v, str) else _val(v)
    k = n.get("kind"); i = str(n.get("id") or "")
    if k == "CONCLUSION":
        return NODE[L_]["CONCLUSION"]
    if k in NODE[L_]:
        return f'{NODE[L_][k]} {i.split(":", 1)[1] if ":" in i else i}'
    return i


def _nq(r_, lang):
    """R03-44 yj (R0343-XL-ENGINE-FR): the next document question, generated by evidence.completeness at this request; the French page sets
    its template words in French typography; the input's stored label/note keep their bytes, and evidence.json keeps the generated bytes."""
    t_ = r_["next_question"]["text"]
    if lang != "fr" or not isinstance(t_, dict):
        return _label(t_, lang)
    return _frtypo.fr_generated(t_.get("fr") or t_.get("en"), t_.get("en"), _frtypo.stored_strings({k: v for k, v in r_.items() if k != "next_question"}))


def _val(v, lang="en"):
    """A stored input value for display. R03-48 wj (R0348-WJ-EVID-01): a per-period value showed as JSON ({"2027": "0"}); it is now
    "2027: 0" (French "2027 : 0"), and a plain decimal is shown with the page's decimal separator. Exact: no rounding, no grouping."""
    if isinstance(v, str) and lang == "fr" and re.fullmatch(r"-?\d+\.\d+", v):
        return v.replace(".", ",")
    if isinstance(v, dict) and v and all(isinstance(k, str) and isinstance(x_, (str, int, float)) for k, x_ in v.items()):
        return " · ".join(f"{k}{_frtypo.colon(lang)} {_val(x_, lang)}" for k, x_ in sorted(v.items()))
    return v if isinstance(v, (str, int, float)) or v is None else json.dumps(v, ensure_ascii=False, sort_keys=True)


def _recon_link(desk, lang, tid, rec, x_):
    """From a question's evidence to the reconciliation editor, in a project holding this question, or to the project list."""
    from v9.delta import rproject as P
    pj = next((r for r in sorted(P.current(desk), key=lambda r: r["id"]) if any(m["kind"] == "QUESTION" and m["id"] == tid for m in r["body"]["members"])), None)
    label = "Comparer les sources" if lang == "fr" else "Compare sources"
    if pj is None:
        return f'<p><a href="{K.esc(K.href("/projects", lang, {}))}">{K.esc("Ajouter cette question à un projet pour comparer ses sources" if lang == "fr" else "Add this question to a project to compare its sources")}</a></p>'
    return f'<p><a href="{K.esc(K.href("/project/recon", lang, {"pid": pj["id"], "tid": tid, "v": rec["version"]}))}">{K.esc(label)}</a></p>'


def load(desk, tkr, q):
    tid = q.get("tid", [""])[0]; vv = q.get("v", [""])[0]
    if not tid:
        ids = TV.theses_for(desk, tkr) if tkr else []
        if not ids:
            raise DeltaRefusal("EVIDENCE", "choose a question")
        tid = ids[0]
    st = TV.store_for(desk); rec = st.get(tid, int(vv) if vv.isdecimal() else None)
    return tid, rec, E.completeness(desk, tid, rec["version"])


def export(desk, q, tkr) -> bytes:
    tid, rec, c = load(desk, tkr, q); t_ = E.trace(desk, tid, rec["version"], c)
    doc = {"schema": "yuclaw.source-ledger-summary/1", "question": {"thesis_id": tid, "version": rec["version"], "cutoff": c["thesis"]["cutoff"]}, "counts": c["counts"], "arithmetic_replay": c["arithmetic_replay"], "inputs": c["inputs"], "trace_edges": t_["edges"], "unresolved": t_["unresolved"], "traversal": {k: t_["traversal"][k] for k in ("complete", "cycles", "truncated")}, "rights": "short quotations and references only; no document included", "human_labels_unchanged": True, "authority": "NONE"}
    return (json.dumps(doc, indent=1, ensure_ascii=False, sort_keys=True) + "\n").encode("utf-8")


def _cite_link(lang, c, ret):
    ci = c["citation"]
    # R03-48 wj (R0348-WJ-SRC-01): the evidence check locates the passage with the citation's own quote; the link dropped it whenever a fact id
    # was present, so a fact absent from the ledger opened the source with "no quotation is stored" while this page said "located". The
    # quote is kept (the source page still prefers the ledger's own locator when the fact is bound there); a quote cut at 300 characters is not sent.
    qt = ci.get("quote") if ci.get("quote") and len(ci.get("quote")) < 300 else None
    return f'<a href="{K.esc(SV.href(lang, ci.get("url"), qt, None, sha=ci.get("sha256"), fact_id=ci.get("fact_id"), ret=ret))}">{K.esc(x("src_view", lang))}</a>' if (ci.get("url") or ci.get("fact_id")) else "—"


def v_evidence(desk, lang, tkr, q) -> bytes:
    e = K.esc
    try:
        tid, rec, c = load(desk, tkr, q)
    except DeltaRefusal as exc:
        return K.refused(K.shell(lang, x("title", lang), "thesis", f'{K.refusal_html(exc, lang)}', {}, tkr), exc)
    ret = K.href("/thesis/evidence", lang, {"tid": tid, "v": rec["version"], "company": c["thesis"]["entity"]}); o = [f'<p class="banner">{e(x("lead", lang))}</p>', f'<p><strong>{e(tid)} v{e(rec["version"])}</strong> · {e(c["thesis"]["cutoff"])}</p>']
    n = c["counts"]; calc = c["arithmetic_replay"]["state"] == "REPRODUCED"
    o.append(f'<p role="status"><strong>{e(x("calc", lang))}</strong>{_frtypo.colon(lang)} {e(x("CALC_OK" if calc else "CALC_BAD", lang))}</p>')
    o.append(K.table(x("sum", lang), [x("sum", lang), ""], [[e(x("req", lang)), e(n["required_inputs"])], [e(x("src", lang)), e(n["source_inputs"])], [e(x("arch", lang)), f'{n["with_archived_bytes"]} / {n["source_inputs"]}'], [e(x("pin", lang)), f'{n["with_pinned_identity"]} / {n["source_inputs"]}'], [e(x("locd", lang)), f'{n["with_located_passage"]} / {n["source_inputs"]}'], [e(x("qok", lang)), f'{n["with_compatible_quantity"]} / {n["source_inputs"]}'], [e(x("asm", lang)), e(n["scenario_or_customer_assumptions"])], [e(x("open", lang)), e(n["unresolved"])], [e(x("rev", lang)), f'{n["source_reviewed"]} / {n["source_inputs"]}'], [e(x("own", lang)), f'{n["owner_accepted"]} / {n["source_inputs"]}']], numeric_from=1))
    rows = []
    for r_ in c["inputs"]:
        if not r_["decisive"]:
            continue
        cs = r_["citations"] or [None]; d0 = cs[0]
        rows.append([e(_label(r_["label"], lang)), e(_val(r_["value"], lang)), e(x("kinds", lang).get(r_["kind"], r_["kind"])), e(_state(d0["transport_integrity"], lang)) if d0 else "—", e(_state(d0["passage_location"], lang)) if d0 else "—", e(qty_label(d0["quantity_reconciliation"], lang)) if d0 else "—", e(_state(d0["source_review"], lang)) if d0 else "—", _cite_link(lang, d0, ret) if d0 else "—"])
    o.append(f'<h2>{e(x("decisive", lang))}</h2>' + K.table(x("decisive", lang), [x("item", lang), x("value", lang), x("kind", lang), x("doc", lang), x("loc", lang), x("qty", lang), x("review", lang), ""], rows, numeric_from=9))
    op = [r_ for r_ in c["inputs"] if r_["gaps"]]
    o.append(f'<h2>{e(x("open_h", lang))}</h2>')
    if op:
        o.append("<ul>" + "".join(f'<li><strong>{e(_label(r_["label"], lang))}</strong>{_frtypo.colon(lang)} {e(_frtypo.sep(lang).join(_gap(g, lang) for g in r_["gaps"]))}' + (f'<br>{e(x("ask", lang))}{_frtypo.colon(lang)} {e(_nq(r_, lang))} ({e(x("unassessed", lang) if r_["next_question"]["effect"] == "UNASSESSED" else ", ".join(r_["research_priority_refs"]))})' if r_.get("next_question") else "") + "</li>" for r_ in op) + "</ul>")
        o.append(f'<p><a href="{e(K.href("/thesis/priority", lang, {"company": c["thesis"]["entity"], "tid": tid, "v": rec["version"]}))}">{e(x("prio", lang))}</a></p>')
    else:
        o.append(f'<p>{e(x("none_open", lang))}</p>')
    qd = [(r_, d_) for r_ in c["inputs"] for d_ in r_["citations"] if qty_lines(d_["quantity_reconciliation"], lang) and (d_["quantity_reconciliation"].get("unresolved") or d_["quantity_reconciliation"].get("interpretation") not in ("VALUE_SHOWN",))]
    if qd:
        o.append(f'<h2>{e(x("qd_h", lang))}</h2><p class="mut">{e(x("qd_n", lang))}</p><ul class="qd">' + "".join(
            f'<li><strong>{e(_label(r_["label"], lang))}</strong> · {e(_val(d_["citation"].get("value"), lang))} {e((d_["citation"].get("unit") or "").replace("_", " "))} · {e(qty_label(d_["quantity_reconciliation"], lang))}<ul>' + "".join(f"<li>{e(t_)}</li>" for t_ in qty_lines(d_["quantity_reconciliation"], lang)) +
            f'</ul> {_cite_link(lang, d_, ret)}<details><summary>{e(x("codes", lang))}</summary><p class="mut"><code>{e(d_["citation"].get("fact_id") or "")}</code> <code>{e(_qty_tech(d_["quantity_reconciliation"]))}</code></p></details></li>' for r_, d_ in qd[:40]) + "</ul>")
    o.append(context_html(c, lang))
    o.append(f'<p class="noprint"><a href="{e(K.href("/thesis/context", lang, {"tid": tid, "v": rec["version"], "company": c["thesis"]["entity"]}))}">{e("Contexte source d’une citation (association provisoire)" if lang == "fr" else "Source context of a citation (draft association)")}</a></p>')
    o.append(_recon_link(desk, lang, tid, rec, x))
    if c["chronology"]["status"] == "CITES_AFTER_CUTOFF":
        o.append(f'<p class="flash" role="status">{e(x("chrono_w", lang))}</p><p><a href="{e(K.href("/review/correction", lang, {"company": c["thesis"]["entity"]}))}">{e(x("corr_link", lang))}</a></p>')
    if c.get("chronology_same_day"):                                      # R03-52 xr (L-CHRONO-CONSISTENCY): the audit states its same-day reading
        from v9.delta import chronology as _CHR
        o.append(f'<p class="mut" data-same-day-rule="G6.SAME-DAY-SOURCE" data-owner-decision="">{e(_CHR.same_day_note(c["chronology_same_day"]["citations"], c["chronology_same_day"]["cutoff"], lang))}</p>')
    late = [(r_, d_) for r_ in c["inputs"] for d_ in r_["citations"] if (d_.get("chronology") or {}).get("state") == "NOT_YET_PUBLIC"]
    if late:
        o.append(f'<h2>{e(x("chrono_h", lang))}</h2><ul>' + "".join(f'<li>{e(_label(r_["label"], lang))}{_frtypo.colon(lang)} {e(x("later", lang))}</li>' for r_, _d in late[:12]) + "</ul>")
    if c.get("draft_attribution") and c["draft_attribution"].get("steps"):
        o.append(f'<details><summary>{e(x("attr_h", lang))}</summary><p class="mut">{e(x("attr_n", lang))}</p><ul>' + "".join(f'<li>{e(st_.get("step"))}: {e(json.dumps(st_.get("contribution"), ensure_ascii=False))}</li>' for st_ in c["draft_attribution"]["steps"]) + "</ul></details>")
    t_ = E.trace(desk, tid, rec["version"], c); byid = {n_["id"]: n_ for n_ in t_["nodes"]}; L_ = "fr" if lang == "fr" else "en"
    items = [f'<li><span class="tag" data-edge="{e(ed["type"])}">{e(EDGE[L_].get(ed["type"], ed["type"]))}</span> {e(_node_txt(byid[ed["from"]], lang))} → {e(_node_txt(byid[ed["to"]], lang))}</li>' for ed in t_["edges"][:200]]     # R03-44 yj (YJ-EVTRACE-01)
    o.append(f'<details><summary>{e(x("trace", lang))}</summary><ol>{"".join(items)}</ol></details>')
    o.append(f'<details><summary>{e(x("tech", lang))}</summary><p class="mut">spec {e(c["thesis"]["spec_digest"])}<br>case {e(c["thesis"]["case_digest"])}<br>inputs {e(c["arithmetic_replay"]["input_bundle"])}</p></details>')
    o.append(f'<p class="noprint"><a href="{e(K.href("/thesis/evidence.json", lang, {"tid": tid, "v": rec["version"], "company": c["thesis"]["entity"]}))}">{e(x("dl", lang))}</a> · <a href="{e(K.href("/thesis", lang, {"company": c["thesis"]["entity"], "tid": tid, "v": rec["version"]}))}">{e(x("back", lang))}</a></p>')
    return K.shell(lang, x("title", lang), "thesis", "".join(o), {"tid": tid, "v": str(rec["version"])}, c["thesis"]["entity"])

# R03-43 xl: French typography (’ and U+00A0 before ; : ! ?) of this module's French display tables; keys, codes and stored records unchanged
from v9.delta import frtypo as _frtypo  # noqa: E402
_frtypo.fr_tables(X, CXT, NAMES)


# R03-49 lead (R0349-LEAD-VISIBLE-KEYS-01): customer names for the proposal fields and states of a cell (ctxbind.FIELDS); display only.
PROP_FIELD = {"reporting_entity": ("Reporting entity", "Entité déclarante"), "consolidation": ("Consolidation", "Périmètre de consolidation"),
              "measure": ("Measure", "Mesure"), "currency": ("Currency", "Devise"), "scale": ("Scale", "Échelle"),
              "sign_convention": ("Sign convention", "Convention de signe"), "period_kind": ("Period kind", "Nature de la période"),
              "measurement_date": ("Measurement date", "Date de mesure"), "duration_start": ("Period start", "Début de la période"),
              "duration_end": ("Period end", "Fin de la période"), "payment_bucket": ("Payment bucket", "Tranche de paiement"),
              "concept": ("Concept (filer tag)", "Concept (balise du déposant)")}
PROP_STATE = {"ONE_VALUE": ("one value", "une valeur"), "NOT_STATED": ("not stated", "non indiqué"),
              "ALTERNATIVES": ("alternatives, none chosen", "possibilités, aucune choisie"), "CONFLICT": ("conflicting values", "valeurs contradictoires")}
PROP_VALUE = {"period_kind": {"INSTANT": ("instant (one date)", "instant (une date)"), "DURATION": ("duration (two dates)", "durée (deux dates)")},
              "consolidation": {"ENTITY_SPECIFIC": ("one entity of the group", "une entité du groupe"), "CONSOLIDATED": ("consolidated group", "groupe consolidé")}}


def prop_field(f, lang) -> str:
    return PROP_FIELD[f][lang == "fr"] if f in PROP_FIELD else str(f).replace("_", " ")


def prop_state(s, lang) -> str:
    return PROP_STATE[s][lang == "fr"] if s in PROP_STATE else ("—" if s is None else str(s).replace("_", " ").lower())


def prop_value(f, v, lang) -> str:
    m = PROP_VALUE.get(f, {}); return m[str(v)][lang == "fr"] if str(v) in m else str(v)
