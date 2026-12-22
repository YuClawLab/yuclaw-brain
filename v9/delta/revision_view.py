"""Browser pages for proposed source revisions and bounded sensitivity (V10 R03-16 S2). Projects → a project → "Source revisions" /
"Révisions de source" and "Sensitivity" / "Sensibilité". Preview writes nothing; Save writes one atomic proposal (drafts only); an
interrupted proposal is listed with Resume and Quarantine. Plain words first; codes and digests under Technical details. No script."""
from __future__ import annotations

import json
import os

from v9.delta import citectx as CX, desk as K, fplan as F, funding_view as FV, project_view as V, research as R, rproject as P, srcrev as SR
from v9.delta.contracts import DeltaRefusal

e = K.esc
T = {"en": {"h": "Source revisions", "lead": "Propose a replacement source context for drafts in this project: see what changes field by field, which saved records depend on it, which references cannot be traced, and recalculate the eligible drafts. Accepted evidence, the real archive and old records never change.",
            "old": "Pinned association (current)", "new": "Replacement (exact saved version)", "cutoff": "Research cutoff (date, UTC end of day; optional)", "preview": "Preview the revision", "save": "Save the proposal", "cancel": "Cancel (nothing is written)",
            "diff": "Field by field", "field": "Field", "was": "Pinned", "now": "Replacement", "state": "Status", "class": "Kind of revision", "support": "Support of dependent claims", "avail": "Available by the cutoff",
            "graph": "Saved records that depend on it (traced)", "path": "Path", "unknown": "Saved records that mention it without a traced dependency (impact unknown)", "ns": "Records that could not be read (not scannable)", "gaps": "Completeness gaps",
            "recalc": "Eligible drafts recalculated (new drafts; the old ones are kept)", "plan": "Plan", "claim_old": "Before", "claim_new": "After", "none": "None.", "all_updated": "Every affected output updated", "not_all": "Not every affected output can be updated: some impacts are unknown or unreadable.",
            "saved": "Proposal saved (draft)", "children": "New drafts", "proposals": "Saved proposals", "incomplete": "Interrupted proposals", "resume": "Resume (preview again and save)", "quarantine": "Quarantine (keep its staged drafts hidden)",
            "no_assoc": "No citation-context association in this isolated workspace yet (make one from a question's evidence page).", "draft": "Draft only. Nothing here reviews a fact, accepts a source or approves anything.",
            "sh": "Sensitivity", "slead": "Tests the combinations a plan declares, in a fixed order, up to a cap. Differences are reported only among tested combinations; with untested combinations the general conclusion is unknown. No probability, value or ranking.",
            "axes": "Declared conditions", "cap": "Cap", "run": "Test", "tested": "Tested combinations", "untested": "Not tested", "matters": "Where a condition changes the result (tested only)", "general": "In general", "save_run": "Save this run", "continue": "Test the remaining combinations",
            "prefix": "Saved prefix replayed", "noaxes": "This plan declares no sensitivity conditions.", "end_cash": "end cash", "tech": "Technical details", "back": "Back to the project"},
     "fr": {"h": "Révisions de source", "lead": "Proposer un contexte source de remplacement pour les brouillons de ce projet : voir ce qui change champ par champ, quels enregistrements en dépendent, quelles mentions ne peuvent être retracées, et recalculer les brouillons admissibles. Les éléments acceptés, l'archive réelle et les anciens enregistrements ne changent jamais.",
            "old": "Association épinglée (actuelle)", "new": "Remplacement (version enregistrée exacte)", "cutoff": "Date limite de recherche (date, fin de journée UTC ; facultatif)", "preview": "Prévisualiser la révision", "save": "Enregistrer la proposition", "cancel": "Annuler (rien n'est écrit)",
            "diff": "Champ par champ", "field": "Champ", "was": "Épinglé", "now": "Remplacement", "state": "Statut", "class": "Nature de la révision", "support": "Étayage des énoncés dépendants", "avail": "Disponible à la date limite",
            "graph": "Enregistrements qui en dépendent (retracés)", "path": "Chemin", "unknown": "Enregistrements qui le mentionnent sans dépendance retracée (impact inconnu)", "ns": "Enregistrements illisibles (non analysables)", "gaps": "Lacunes d'exhaustivité",
            "recalc": "Brouillons admissibles recalculés (nouveaux brouillons ; les anciens sont conservés)", "plan": "Plan", "claim_old": "Avant", "claim_new": "Après", "none": "Aucun.", "all_updated": "Toutes les sorties concernées mises à jour", "not_all": "Toutes les sorties concernées ne peuvent pas être mises à jour : certains impacts sont inconnus ou illisibles.",
            "saved": "Proposition enregistrée (brouillon)", "children": "Nouveaux brouillons", "proposals": "Propositions enregistrées", "incomplete": "Propositions interrompues", "resume": "Reprendre (prévisualiser et enregistrer)", "quarantine": "Mettre en quarantaine (garder ses brouillons masqués)",
            "no_assoc": "Aucune association de contexte de citation dans cet espace isolé (à créer depuis la page des éléments probants d'une question).", "draft": "Provisoire uniquement. Rien ici ne valide un fait, n'accepte une source ni n'approuve quoi que ce soit.",
            "sh": "Sensibilité", "slead": "Teste les combinaisons déclarées par un plan, dans un ordre fixe, jusqu'à un plafond. Les écarts ne sont indiqués que parmi les combinaisons testées ; s'il reste des combinaisons non testées, la conclusion générale est inconnue. Ni probabilité, ni valeur, ni classement.",
            "axes": "Conditions déclarées", "cap": "Plafond", "run": "Tester", "tested": "Combinaisons testées", "untested": "Non testées", "matters": "Où une condition change le résultat (testé seulement)", "general": "En général", "save_run": "Enregistrer ce passage", "continue": "Tester les combinaisons restantes",
            "prefix": "Préfixe enregistré rejoué", "noaxes": "Ce plan ne déclare aucune condition de sensibilité.", "end_cash": "trésorerie finale", "tech": "Détails techniques", "back": "Retour au projet"}}
WORDS = {"en": {"UNCHANGED": "unchanged", "CHANGED": "changed", "NOT_CHECKED": "not checked", "NOT_STATED": "not stated", "NEW_PERIOD": "a new period (separately dated draft)", "RESTATEMENT": "a restatement (new information at its own publication time)",
                "PROVENANCE_ONLY": "same numbers, different document or locator (arithmetic unchanged; support needs a new check)", "CONTEXT_CHANGE": "the context changed", "CONTEXT_CONFLICT": "the context conflicts with the dependent drafts", "NO_CHANGE": "no change", "DOCUMENT_REVISION": "a new version of a cited document (each cited line is read again in the new bytes)",
                "BLOCKED": "blocked until rechecked", "NEEDS_NEW_CHECK": "needs a new check", "AVAILABLE": "available", "UNAVAILABLE": "not yet available", "UNKNOWN": "unknown", "RECALCULATED": "recalculated", "INVALID": "invalid",
                "MATTERS": "changes the result", "UNCHANGED_IN_EVERY_TESTED_CASE": "unchanged in every tested case", "NOT_SCANNABLE_RECORDS": "unreadable records", "IMPACT_UNKNOWN_RECORDS": "impact-unknown records", "DANGLING_REFERENCES": "references to missing records", "INVENTORY_CAPPED": "inventory capped"},
         "fr": {"UNCHANGED": "inchangé", "CHANGED": "modifié", "NOT_CHECKED": "non vérifié", "NOT_STATED": "non indiqué", "NEW_PERIOD": "une nouvelle période (brouillon daté séparément)", "RESTATEMENT": "un retraitement (information nouvelle à sa propre date de publication)",
                "PROVENANCE_ONLY": "mêmes chiffres, autre document ou emplacement (calcul inchangé ; étayage à revérifier)", "CONTEXT_CHANGE": "le contexte a changé", "CONTEXT_CONFLICT": "le contexte contredit les brouillons dépendants", "NO_CHANGE": "aucun changement", "DOCUMENT_REVISION": "une nouvelle version d’un document cité (chaque ligne citée est relue dans les nouveaux octets)",
                "BLOCKED": "bloqué jusqu'à revérification", "NEEDS_NEW_CHECK": "à revérifier", "AVAILABLE": "disponible", "UNAVAILABLE": "pas encore disponible", "UNKNOWN": "inconnu", "RECALCULATED": "recalculé", "INVALID": "non valide",
                "MATTERS": "change le résultat", "UNCHANGED_IN_EVERY_TESTED_CASE": "inchangé dans chaque cas testé", "NOT_SCANNABLE_RECORDS": "enregistrements illisibles", "IMPACT_UNKNOWN_RECORDS": "enregistrements à impact inconnu", "DANGLING_REFERENCES": "références vers des enregistrements manquants", "INVENTORY_CAPPED": "inventaire plafonné"}}
DISP = {"en": {"CHILD_CREATED": "new draft created", "UNRESOLVED": "unresolved", "UNKNOWN_IMPACT": "impact unknown", "NOT_VERSIONED_BY_DESIGN": "not versioned by design", "OUT_OF_PROJECT": "outside this project (listed, never written)",
                "LOCATOR_NOT_FOUND": "the cited line is not in the new document", "LOCATOR_AMBIGUOUS": "the cited line appears more than once in the new document", "NEW_BYTES_UNAVAILABLE": "the new document is not in this workspace's archive",
                "NO_TYPED_DERIVATION": "nothing in it takes a value from the revised source", "BLOCKED_BY_UNRESOLVED_CONTEXT": "a context it cites could not be revised", "BLOCKED_BY_UNRESOLVED_PLAN": "its plan could not be revised",
                "CONTEXT_UNIT_OR_CURRENCY_CONFLICT": "the new context's currency or scale differs from the plan (nothing is converted)", "NEW_CONTEXT_HAS_NO_VALUE": "the new context states no value",
                "STANDALONE_BINDING_NOT_REVISED": "a binding no affected context owns", "HOLDINGS_RELOAD_REQUIRED": "load the holdings again from the new document (nothing is carried over)", "NO_DERIVATION_RULE": "this kind of record is rechecked by hand", "SUPERSEDED_VERSION": "an older version (the latest one carries the revision)",
                "EARLIER_REVISION_RECORD": "a record of an earlier revision", "FUNDING_EXPORT": "the workbook export stays bound to its plan: export again from the new plan", "SENSITIVITY": "run the sensitivity again on the new plan",
                "COMPANY_LINK": "save the company link again from the new plan, holdings or document", "CHECKPOINT": "checkpoints are never rewritten", "PROJECT": "the project itself is not changed",
                "COMPLETE": "Complete: every affected record has a new draft or a stated reason it is not versioned.", "PARTIAL": "Partial: the records marked unresolved or impact unknown are not updated by this proposal.",
                "disp_h": "Every affected record (one outcome each)", "record": "Record", "kind": "Kind", "outcome": "Outcome", "why": "Why / next", "blocked": "Blocked by", "reresolved": "Contexts re-read from the new document",
                "value": "Value", "row": "Line", "check": "Check", "doc_h": "Revise a source document", "doc_old": "Document now cited (exact bytes)", "doc_new": "New document (exact bytes in this workspace)", "or": "or",
                "assoc_h": "Replace an association version", "doc_preview": "Preview the document revision", "end_cash": "End cash", "paid": "Paid", "counts": "Counted", "union": "affected records", "sum": "outcomes"},
        "fr": {"CHILD_CREATED": "nouveau brouillon créé", "UNRESOLVED": "non résolu", "UNKNOWN_IMPACT": "impact inconnu", "NOT_VERSIONED_BY_DESIGN": "non versionné par conception", "OUT_OF_PROJECT": "hors de ce projet (listé, jamais écrit)",
                "LOCATOR_NOT_FOUND": "la ligne citée est absente du nouveau document", "LOCATOR_AMBIGUOUS": "la ligne citée apparaît plusieurs fois dans le nouveau document", "NEW_BYTES_UNAVAILABLE": "le nouveau document n'est pas dans l'archive de cet espace",
                "NO_TYPED_DERIVATION": "rien n'y prend une valeur de la source révisée", "BLOCKED_BY_UNRESOLVED_CONTEXT": "un contexte cité n'a pas pu être révisé", "BLOCKED_BY_UNRESOLVED_PLAN": "son plan n'a pas pu être révisé",
                "CONTEXT_UNIT_OR_CURRENCY_CONFLICT": "la devise ou l'échelle du nouveau contexte diffère du plan (rien n'est converti)", "NEW_CONTEXT_HAS_NO_VALUE": "le nouveau contexte n'indique aucune valeur",
                "STANDALONE_BINDING_NOT_REVISED": "une liaison qu'aucun contexte concerné ne porte", "HOLDINGS_RELOAD_REQUIRED": "chargez de nouveau les avoirs depuis le nouveau document (rien n’est reporté)", "NO_DERIVATION_RULE": "ce type d'enregistrement se revérifie à la main", "SUPERSEDED_VERSION": "une version antérieure (la plus récente porte la révision)",
                "EARLIER_REVISION_RECORD": "un enregistrement d'une révision antérieure", "FUNDING_EXPORT": "l'export de classeur reste lié à son plan : exportez de nouveau depuis le nouveau plan", "SENSITIVITY": "relancez la sensibilité sur le nouveau plan",
                "COMPANY_LINK": "enregistrez de nouveau le lien d’entreprise à partir du nouveau plan, des nouveaux avoirs ou du nouveau document", "CHECKPOINT": "les points de contrôle ne sont jamais réécrits", "PROJECT": "le projet lui-même n'est pas modifié",
                "COMPLETE": "Complète : chaque enregistrement concerné a un nouveau brouillon ou une raison indiquée de ne pas l'être.", "PARTIAL": "Partielle : les enregistrements non résolus ou à impact inconnu ne sont pas mis à jour par cette proposition.",
                "disp_h": "Chaque enregistrement concerné (un seul résultat chacun)", "record": "Enregistrement", "kind": "Type", "outcome": "Résultat", "why": "Pourquoi / suite", "blocked": "Bloqué par", "reresolved": "Contextes relus dans le nouveau document",
                "value": "Valeur", "row": "Ligne", "check": "Vérification", "doc_h": "Réviser un document source", "doc_old": "Document cité aujourd'hui (octets exacts)", "doc_new": "Nouveau document (octets exacts dans cet espace)", "or": "ou",
                "assoc_h": "Remplacer une version d'association", "doc_preview": "Prévisualiser le document révisé", "end_cash": "Trésorerie finale", "paid": "Payé", "counts": "Décompte", "union": "enregistrements concernés", "sum": "résultats"}}


def _colon(lang) -> str:
    """R03-42 wc: a label's colon; French puts a no-break space before it."""
    return "\u00a0:" if lang == "fr" else ":"


def dw(k, lang):
    return DISP["fr" if lang == "fr" else "en"].get(str(k), str(k))


REFUSALS_FR = {"SRCREV_STALE_PREVIEW": "Un élément référencé a changé depuis l'aperçu. Rien n'a été écrit ; prévisualisez à nouveau.", "SRCREV_QUARANTINED": "Cette demande a été mise en quarantaine après une interruption. Prévisualisez à nouveau.",
               "NOT_AN_ISOLATED_WORKSPACE": "Les révisions ne sont proposées que dans un espace isolé (fictif ou copié). Rien n'a été écrit.", "SRCREV_INTERRUPTED": "Enregistrement interrompu avant la fin. La proposition est listée comme interrompue ; reprenez-la ou mettez-la en quarantaine.",
               "SENS_LIMIT": "Trop de combinaisons déclarées. Rien n'a été exécuté.", "SRCREV_INPUT": "Document inconnu ou non vérifiable dans cet espace. Rien n'a été écrit.",
               "SRCREV_NO_CHANGE": "Le nouveau document a les mêmes octets que le document cité : il n’y a rien à réviser et rien n’a été écrit.",
               "SRCREV_NO_CHANGE:ASSOCIATION": "La nouvelle association est la même version que l’association citée (ou en reprend exactement le contenu) : il n’y a rien à réviser et rien n’a été écrit.",
               "SRCREV_NOT_AVAILABLE_AT_CUTOFF": "Le nouveau document n’est pas montré comme publié à la date limite de recherche : il ne peut pas étayer des brouillons datés de cette date. Rien n’a été écrit ; prévisualisez sans date limite ou avec une date limite postérieure à sa publication."}

# R03-38 W05: old/new document identity, availability at the cutoff, the inventory by category and newly arrived copies of cited documents
DOCW = {"en": {"docs_h": "The two documents", "side": "", "old": "Document now cited", "new": "New document", "title": "Title", "url": "Address", "sha": "Exact bytes (sha256)", "pub": "Published (every recorded time)",
               "period": "Event or period date of the cited values (not a publication time)",
               "ret": "Retrieved", "bytes": "Archived bytes", "avail": "Available at the research cutoff", "nocut": "no cutoff given: new drafts are dated as of now", "not_stated": "not stated",
               "VERIFIED": "re-read and verified", "SOURCE_MISSING": "missing from the archive", "SOURCE_CHANGED": "changed on disk (does not match its hash)", "NO_DOCUMENT": "not in this workspace's archive", "SOURCE_UNREADABLE": "unreadable", "NOT_CHECKED_LIMIT": "not checked (size or time limit)",
               "SAME_ADDRESS_DIFFERENT_BYTES": "Same address, different bytes: a new version was retrieved from the same address.", "DIFFERENT_ADDRESS": "Different addresses: you are replacing one document by another.", "IDENTICAL_BYTES": "Identical bytes: nothing to revise.",
               "rule": "A document supports a draft dated at a research cutoff only if its recorded publication is on or before that cutoff. Retrieval time is never availability. Records already saved keep the document they cite, so results at an earlier cutoff stay reproducible.",
               "blocked": "Saving is refused for this cutoff", "cat_h": "What this revision touches, by category", "cat_none": "none found among the {n} records traced or scanned", "remain": "Remaining uncertainty",
               "claims": "Claims (source contexts and bindings)", "inputs": "Inputs taken from the new document", "questions": "Questions", "calculations": "Calculations (plans, bridges, sensitivity, financing)", "briefs": "Briefs",
               "workbook_exports": "Workbook exports", "etf_relationships": "ETF relationships (holdings snapshots, company links)", "packages": "Packages and checkpoints", "other": "Other records", "uncertainty": "Remaining uncertainty",
               "pkg_note": "A project package is built from the current records when you download it: download it again after saving. Packages already sent are not tracked here.", "assumption_kept": "assumption kept; its supporting context changed",
               "arr_h": "New copies of the documents this project cites", "arr_lead": "Copies retrieved later from the same address. Preview first: nothing is written until you save, and only new drafts are written.",
               "arr_prev": "Preview the impact", "arr_dup": "same bytes retrieved {n} times: one document, nothing to revise", "arr_gone": "bytes not in the archive: cannot be previewed", "arr_none": "No other copy of the cited documents is in this workspace's archive.",
               "noprev": "This preview cannot be shown"},
        "fr": {"docs_h": "Les deux documents", "side": "", "old": "Document cité aujourd’hui", "new": "Nouveau document", "title": "Titre", "url": "Adresse", "sha": "Octets exacts (sha256)", "pub": "Publié (toutes les dates enregistrées)",
               "period": "Date d’événement ou de période des valeurs citées (ce n’est pas une date de publication)",
               "ret": "Récupéré", "bytes": "Octets archivés", "avail": "Disponible à la date limite de recherche", "nocut": "aucune date limite : les nouveaux brouillons sont datés d’aujourd’hui", "not_stated": "non indiqué",
               "VERIFIED": "relus et vérifiés", "SOURCE_MISSING": "absents de l’archive", "SOURCE_CHANGED": "modifiés sur le disque (ne correspondent pas à leur empreinte)", "NO_DOCUMENT": "absent de l’archive de cet espace", "SOURCE_UNREADABLE": "illisibles", "NOT_CHECKED_LIMIT": "non vérifiés (limite de taille ou de temps)",
               "SAME_ADDRESS_DIFFERENT_BYTES": "Même adresse, octets différents : une nouvelle version a été récupérée à la même adresse.", "DIFFERENT_ADDRESS": "Adresses différentes : vous remplacez un document par un autre.", "IDENTICAL_BYTES": "Octets identiques : rien à réviser.",
               "rule": "Un document n’étaye un brouillon daté d’une date limite de recherche que si sa publication enregistrée est antérieure ou égale à cette date. L’heure de récupération n’est jamais une disponibilité. Les enregistrements déjà sauvegardés gardent le document qu’ils citent : les résultats à une date limite antérieure restent reproductibles.",
               "blocked": "L’enregistrement est refusé pour cette date limite", "cat_h": "Ce que touche cette révision, par catégorie", "cat_none": "aucun parmi les {n} enregistrements retracés ou parcourus", "remain": "Incertitude restante",
               "claims": "Énoncés (contextes sources et liaisons)", "inputs": "Données tirées du nouveau document", "questions": "Questions", "calculations": "Calculs (plans, ponts, sensibilité, financement)", "briefs": "Notes",
               "workbook_exports": "Exports de classeur", "etf_relationships": "Relations avec les FNB (relevés d’avoirs, liens d’entreprise)", "packages": "Dossiers et points de contrôle", "other": "Autres enregistrements", "uncertainty": "Incertitude restante",
               "pkg_note": "Un dossier de projet est construit à partir des enregistrements actuels quand vous le téléchargez : téléchargez-le de nouveau après l’enregistrement. Les dossiers déjà envoyés ne sont pas suivis ici.", "assumption_kept": "hypothèse conservée ; son contexte d’appui a changé",
               "arr_h": "Nouvelles copies des documents cités par ce projet", "arr_lead": "Copies récupérées plus tard à la même adresse. Prévisualisez d’abord : rien n’est écrit avant l’enregistrement, et seuls de nouveaux brouillons sont écrits.",
               "arr_prev": "Prévisualiser l’impact", "arr_dup": "mêmes octets récupérés {n} fois : un seul document, rien à réviser", "arr_gone": "octets absents de l’archive : aperçu impossible", "arr_none": "Aucune autre copie des documents cités n’est dans l’archive de cet espace.",
               "noprev": "Cet aperçu ne peut pas être affiché"}}


def dc(k, lang):
    return DOCW["fr" if lang == "fr" else "en"].get(k, k)


def documents_html(lang, docs, blocked=None, *, desk=None, periods=None) -> str:
    """Old and new document identity, publication, retrieval, archived-bytes state and availability at the cutoff. R03-40 wd: every recorded
    publication time (a conflict is shown, never the first one only), the event/period date of the cited values labelled as such, and —
    with the workspace at hand — each document's full publication evidence and the date the cutoff rule used (document_identity's basis)."""
    if not docs or not (docs.get("old") or docs.get("new")):
        return ""
    from v9.delta import pubevidence as PE
    def pubs(d_):
        t_ = d_.get("publications_recorded") or ([d_["published_at"]] if d_.get("published_at") else [])
        return (" / ".join(e(x) for x in t_) + (f' <strong data-doc-pub-conflict="1">({e(PE.w("differ", lang))})</strong>' if len(SR.instant_groups(t_)) > 1 else "")) if t_ else e(dc("not_stated", lang))
    def per(side):
        ps = (periods or {}).get(side) or []
        return "<br>".join(f'<span data-period="{e(p_.get("read") or "")}" data-period-heading="{e(p_.get("heading") or "")}"{UNMATCHED_ATTR if p_.get("unmatched") else ""}>{e(p_.get("heading") or "—")}' + (f' ({e(PE.w("per_read", lang))} {e(p_["read"])})' if p_.get("read") else "")
                           + (f' — {e(PE.w("per_unmatched", lang))}' if p_.get("unmatched") else "") + "</span>" for p_ in ps) or "—"
    def col(d_, side):
        if not d_:
            return ["—"] * 8
        av = d_.get("availability")
        return [e(d_.get("title") or "—"), e(", ".join(d_.get("urls") or []) or "—"), f'<code>{e(d_["sha256"][:16])}…</code>', pubs(d_), per(side),
                e(", ".join(str(r_.get("retrieved_at")) for r_ in d_.get("retrievals") or []) or "—"), f'<span data-bytes-state="{e(d_.get("bytes_state") or "")}">{e(dc(d_.get("bytes_state") or "", lang))}</span>',
                (f'<span data-doc-avail="{e(av["state"])}">{e(wd(av["state"], lang))}</span>' if av else e(dc("nocut", lang)))]
    o, n = col(docs.get("old"), "old"), col(docs.get("new"), "new"); heads = ("title", "url", "sha", "pub", "period", "ret", "bytes", "avail")
    rows = [[e(dc(h, lang)), o[i], n[i]] for i, h in enumerate(heads)]
    out = [f'<section data-documents="1"><h3>{e(dc("docs_h", lang))}</h3>', K.table(dc("docs_h", lang), ["", dc("old", lang), dc("new", lang)], rows, numeric_from=9)]
    rel = (docs.get("relation") or {}).get("code")
    if rel:
        out.append(f'<p data-doc-relation="{e(rel)}">{e(dc(rel, lang))}</p>')
    out.append(f'<p class="mut">{e(dc("rule", lang))}</p>')
    if desk is not None:
        from v9.delta import source_view as SV
        for side in ("new", "old"):
            d_ = docs.get(side)
            if not d_:
                continue
            ev = PE.evidence(desk, d_["sha256"]); url = (d_.get("urls") or [None])[0]; c = (docs.get("cutoff") or {}).get("date")
            link = (f'<p><a href="{e(K.href("/source", lang, {"url": url, "sha": d_["sha256"]} | ({"cutoff": c} if c else {})))}">{e(PE.w("evid", lang))} — {e(dc(side, lang))}</a></p>' if url else "")
            out.append(f'<details{" open" if side == "new" else ""} data-doc-side="{side}"><summary>{e(dc(side, lang))} — {e(PE.w("evid", lang))}</summary>{PE.document_html(lang, ev, d_.get("cutoff_basis"))}{link}</details>')
    if blocked:
        out.append(f'<p class="flash" role="alert" data-save-blocked="{e(blocked["code"])}"><strong>{e(dc("blocked", lang))}.</strong> {e(REFUSALS_FR.get(blocked["code"], blocked["detail"]) if lang == "fr" else blocked["detail"])}</p>')
    return "".join(out) + "</section>"


UNMATCHED_ATTR = ' data-period-unmatched="1"'


def periods(desk, pv) -> dict:
    """R03-40 wd: the event/period date of the cited values on each side (what a value is about — never a publication time), read from the
    documents' stated table structure: the column heading of the cited cell as written and the date it reads as. When a cited cell is not
    located in the new document (the revision leaves it unresolved), the headings of the same row label there are listed and marked as not
    matched to the cited column; nothing is chosen."""
    from v9.delta import tables as TB
    st = R.ResearchStore(desk.root); out = {"old": [], "new": []}; docs: dict = {}
    def extract(sha):
        if sha not in docs:
            raw = CX._raw(desk, sha) if sha else None
            docs[sha] = TB.extract(raw) if raw is not None and not raw.startswith(b"%PDF") else None
        return docs[sha]
    def add(side, heading, read, unmatched=False):
        it = {"heading": heading, "read": read, "unmatched": unmatched}
        if it not in out[side]:
            out[side].append(it)
    def cell(sha, loc):
        d_ = extract(sha); loc = loc or {}
        for t_ in (d_ or {}).get("tables") or []:
            if t_.get("index") != loc.get("table"):
                continue
            for r_ in t_["rows"]:
                if r_["row"] == loc.get("row"):
                    for v in r_["values"]:
                        if v["col"] == loc.get("col"):
                            return " / ".join(v.get("headers") or []) or None, (v.get("period") or {}).get("end")
        return " / ".join(loc.get("headers") or []) or None, None
    def row_cells(sha, label):
        for t_ in (extract(sha) or {}).get("tables") or []:
            for r_ in t_["rows"]:
                if r_.get("label") == label:
                    for v in r_["values"]:
                        if v.get("role") == "VALUE":
                            yield " / ".join(v.get("headers") or []) or None, (v.get("period") or {}).get("end")
    try:
        if (pv.get("root") or {}).get("mode") == "ASSOCIATION":
            for side in ("old", "new"):
                ref = (pv.get("content") or {}).get(side) or {}; b = st.get(ref["id"], int(ref["rev"]))["body"]
                add(side, *cell((b.get("citation") or {}).get("sha256"), b.get("locator")))
        else:
            old_sha, new_sha = (pv.get("content") or {}).get("old_document"), (pv.get("content") or {}).get("new_document")
            kids = {c["key"]: c for c in pv.get("children") or [] if c["kind"] == "CITATION_CONTEXT"}
            for x in pv.get("partition") or []:
                if x.get("kind") != "CITATION_CONTEXT" or "@" not in x["key"]:
                    continue
                cid, _, rev = x["key"].rpartition("@"); b = st.get(cid, int(rev))["body"]
                add("old", *cell(old_sha, b.get("locator")))
                c = kids.get(x["key"])
                if c:
                    add("new", *cell(new_sha, (c.get("derived") or {}).get("locator") or (c.get("body") or {}).get("locator")))
                else:
                    for h_, r_ in row_cells(new_sha, (b.get("locator") or {}).get("row_label")):
                        add("new", h_, r_, True)
    except (DeltaRefusal, KeyError, ValueError, TypeError):
        pass
    return out


def categories_html(lang, bc) -> str:
    """The inventory grouped by category; empty categories say what was searched."""
    if not bc:
        return ""
    n = bc.get("searched") or 0; out = [f'<section data-by-category="1"><h3>{e(dc("cat_h", lang))}</h3><dl>']
    for c in SR.CATEGORIES:
        rows = bc["categories"].get(c) or []
        if c == "other" and not rows:
            continue
        out.append(f'<dt data-category="{e(c)}" data-category-count="{len(rows)}">{e(dc(c, lang))} ({len(rows)})</dt>')
        if not rows:
            out.append(f'<dd>{e(dc("cat_none", lang).format(n=n))}</dd>')
        elif c == "inputs":
            out.append("<dd><ul class=c>" + "".join(f'<li data-input="{e(r_["key"])}:{e(str(r_.get("item")))}">{e(r_["key"])} · {e(str(r_.get("item")))} · {e(FIELD_W["fr" if lang == "fr" else "en"].get(str(r_.get("field") or ""), str(r_.get("field") or "")) if lang == "fr" else str(r_.get("field") or ""))}{_colon(lang)} {e(str(r_.get("old")))} → {e(str(r_.get("new")))}'
                                                  + (f' — {e(dc("assumption_kept", lang))}' if r_.get("warning") else "") + "</li>" for r_ in rows) + "</ul></dd>")
        else:
            out.append("<dd><ul class=c>" + "".join(f'<li data-cat-item="{e(r_["key"])}">{e(r_["key"])}' + (f' ({e(kd(r_.get("kind"), lang))})' if r_.get("kind") else "")
                                                  + f' — {e(dw(r_.get("disposition") or "", lang) if r_.get("disposition") in DISP["en"] else FV.wd(r_.get("disposition"), lang))}'
                                                  + (f' — {e(dw(r_["reason"], lang))}' if r_.get("reason") else (f' — {e(dw(r_["next"], lang) if r_["next"] in DISP["en"] else r_["next"])}' if r_.get("next") and c != "uncertainty" else ""))
                                                  + (f' — {e(dw(r_["why"], lang) if r_["why"] in DISP["en"] else wd(r_["why"], lang))}' if c == "uncertainty" and r_.get("why") and r_.get("why") != r_.get("reason") else "") + "</li>" for r_ in rows) + "</ul></dd>")
        if c == "packages":
            out.append(f'<dd class="mut" data-package-note="1">{e(dc("pkg_note", lang))}</dd>')
    return "".join(out) + "</dl></section>"


def arrivals_html(desk, lang, pid, cited: list) -> str:
    """Later copies of each cited document retrieved from the same address (read-only). Duplicate retrievals of the same bytes are one
    document; a copy whose bytes are not on file cannot be previewed."""
    from v9.delta import pubevidence as PE, srcindex as SI
    idx = SI.load(desk.root) or {"documents": {}}; items = []
    for sha, _lb in cited:
        dd = idx["documents"].get(sha) or {}
        urls = sorted({ev.get("url") for ev in dd.get("events") or [] if ev.get("url")})
        if len(dd.get("events") or []) > 1:
            items.append(f'<li data-arrival-dup="{e(sha)}"><code>{e(sha[:12])}</code> — {e(dc("arr_dup", lang).format(n=len(dd["events"])))}</li>')
        for u in urls:
            for sn in SI.snapshots(desk.root, u):
                if sn["sha256"] == sha:
                    continue
                ok = CX._raw(desk, sn["sha256"]) is not None
                act = V.a("/project/revisions", lang, dc("arr_prev", lang), pid=pid, mode="doc", doc_old=sha, doc_new=sn["sha256"], go="1") if ok else e(dc("arr_gone", lang))
                items.append(f'<li data-arrival="{e(sha)}:{e(sn["sha256"])}" data-arrival-bytes="{"VERIFIED" if ok else "NOT_ON_FILE"}">{e(u)} — {e(dc("pub", lang))} <span data-arrival-pub="{e(sn["sha256"])}">{e(PE.times_label(desk, sn["sha256"], lang))}</span> · {e(dc("ret", lang))} {e(sn.get("retrieved_at") or "—")} · <code>{e(sha[:12])}</code> → <code>{e(sn["sha256"][:12])}</code> — {act}</li>')
    body = "<ul class=c>" + "".join(items) + "</ul>" if items else f'<p>{e(dc("arr_none", lang))}</p>'
    return f'<section data-arrivals="{len(items)}"><h2>{e(dc("arr_h", lang))}</h2><p class="mut">{e(dc("arr_lead", lang))}</p>{body}</section>'


FIELDS = {"en": {"logical_source": "cited item", "doc_sha256": "document", "locator": "location in the document", "entity": "entity", "currency": "currency", "unit_scale": "unit and scale", "measure": "measure",
                "period": "period or instant", "payment_bucket": "payment bucket", "restriction": "restriction", "sign_convention": "sign convention", "value": "value", "interpretation": "interpretation"},
          "fr": {"logical_source": "élément cité", "doc_sha256": "document", "locator": "emplacement dans le document", "entity": "entité", "currency": "devise", "unit_scale": "unité et échelle", "measure": "mesure",
                "period": "période ou instant", "payment_bucket": "tranche d'échéance", "restriction": "restriction", "sign_convention": "convention de signe", "value": "valeur", "interpretation": "interprétation"}}


KINDS = {"en": {"FUNDING_PLAN": "funding plan", "NOTE": "note", "CITATION_CONTEXT": "source context", "CONTEXT_BINDING": "context binding", "SOURCE_REVISION": "source revision", "SENSITIVITY": "sensitivity run", "COMPANY_LINK": "company link", "ETF_HOLDINGS": "holdings snapshot", "FUNDING_EXPORT": "workbook export", "PROJECT": "project", "CHECKPOINT": "checkpoint"},
         "fr": {"FUNDING_PLAN": "plan de financement", "NOTE": "note", "CITATION_CONTEXT": "contexte source", "CONTEXT_BINDING": "liaison de contexte", "SOURCE_REVISION": "révision de source", "SENSITIVITY": "passage de sensibilité", "COMPANY_LINK": "lien d'entreprise", "ETF_HOLDINGS": "relevé d'avoirs", "FUNDING_EXPORT": "export de classeur", "PROJECT": "projet", "CHECKPOINT": "point de contrôle"}}


def kd(k, lang):
    return KINDS["fr" if lang == "fr" else "en"].get(k or "", (k or "").lower().replace("_", " "))


def t(k, lang):
    return T["fr" if lang == "fr" else "en"][k]


def wd(k, lang):
    return WORDS["fr" if lang == "fr" else "en"].get(str(k), FV.wd(k, lang))


def refusal(exc, lang):
    code = getattr(exc, "code", None)
    if lang == "fr" and f'{code}:{getattr(exc, "mode", "")}' in REFUSALS_FR:              # R0338-IR-05: a mode-specific wording (association)
        return REFUSALS_FR[f'{code}:{exc.mode}']
    if lang == "fr" and code in REFUSALS_FR:
        return REFUSALS_FR[code]
    return FV.refusal(exc, lang)


def _assoc_versions(desk):
    st = R.ResearchStore(desk.root); out = []
    for rec in st.current("CITATION_CONTEXT"):
        for h in st.history(rec["id"]):
            out.append((f'{h["id"]}@{h["revision"]}', f'{h["id"]} v{h["revision"]} — {h["body"]["citation"]["fact_id"]}'))
    return out


def _docs(desk, pid, lang="en"):
    """(documents the project's contexts cite, every document of this workspace's archive): exact bytes only, by sha256."""
    from v9.delta import pubevidence as PE, srcindex as SI
    st = R.ResearchStore(desk.root); idx = SI.load(desk.root) or {"documents": {}}
    def label(sha):                                                               # R03-40 wd: every recorded publication time, in the page language
        d = (idx["documents"].get(sha) or {}); pub = (d.get("publication") or [{}])[0]
        return f'{pub.get("title") or "document"} — {PE.w("pub_label", lang)} {PE.times_label(desk, sha, lang)} — {sha[:12]}'
    cited = sorted({r["body"]["citation"]["sha256"] for r in st.current("CITATION_CONTEXT") if r["body"].get("project") == pid and (r["body"].get("citation") or {}).get("sha256")}
                   | {str(i_.get("oid") or "").split(":")[0] for r in st.current("BRIDGE") if r["body"].get("project") == pid for i_ in r["body"].get("inputs") or []}   # R03-30: documents pinned by the project's period bridges
                   | {(r["body"].get("source") or {}).get("doc_sha256") or "" for r in st.current("ETF_HOLDINGS") if r["body"].get("project") == pid}                     # R03-39 wc: holdings files
                   | {(((r["body"].get("condition") or {}).get("statement")) or {}).get("doc_sha256") or "" for r in st.current("COMPANY_LINK") if r["body"].get("project") == pid} - {""})   # R03-39 wc: quoted company documents
    return [(s_, label(s_)) for s_ in cited], [(s_, label(s_)) for s_ in sorted(idx["documents"])]


def _get(desk, v):
    cid, _, rev = (v or "").rpartition("@")
    if not cid or not rev.isdecimal():                                            # R03-39 W02: a malformed reference is a refusal, not an internal error
        raise DeltaRefusal("SRCREV_REFERENCE", f"a reference must be written as ID@REVISION ({str(v)[:80]})")
    return R.ResearchStore(desk.root).get(cid, int(rev))


def _cutoff(q):
    d = V.q1(q, "cutoff").strip()
    return {"date": d, "calendar": "UTC_END_OF_DAY"} if d else None


def _nav(lang, pid):
    return '<nav aria-label="revisions">' + " · ".join(V.a(p, lang, txt, pid=pid) for p, txt in (("/project/revisions", t("h", lang)), ("/project/sensitivity", t("sh", lang)), ("/project/funding", FV.t("h", lang)))) + "</nav>"


def partition_html(lang, part, manifest) -> str:
    rows = []
    for x in part:
        why = x.get("reason") or ("" if x["disposition"] == "CHILD_CREATED" else x["disposition"])
        nxt = dw(why, lang) if why else ""
        if x["disposition"] == "UNKNOWN_IMPACT":
            nxt = (", ".join(x.get("references") or []))
        rows.append([e(x["key"]), e(kd(x["kind"], lang)), f'<span data-disposition="{e(x["disposition"])}" data-key="{e(x["key"])}" data-reason="{e(x.get("reason") or "")}">{e(dw(x["disposition"], lang))}</span>', e(nxt), e(", ".join(x.get("blocked_by") or []))])
    out = K.table(dw("disp_h", lang), [dw("record", lang), dw("kind", lang), dw("outcome", lang), dw("why", lang), dw("blocked", lang)], rows, numeric_from=9)
    c = manifest["dispositions"]
    out += f'<p data-union="{e(manifest["union"])}" data-partition-closed="{str(manifest["partition_closed"]).lower()}">{e(dw("counts", lang))}{_colon(lang)} {e(manifest["union"])} {e(dw("union", lang))} = ' + " + ".join(f'{e(v)} {e(dw(k, lang))}' for k, v in c.items()) + "</p>"
    out += f'<p data-completeness="{e(manifest["completeness"])}"><strong>{e(dw(manifest["completeness"], lang))}</strong></p>'
    return out


HO = {"en": {"h": "Next steps on their own pages", "lead": "These records are not re-derived by this revision. Each keeps its saved version; open it to preview and save a new version from the new document.",
              "HOLDINGS_RELOAD": "reload holdings {r} from the new document (preview the difference)", "LINK_RECHECK": "recheck company link {r} in the new document"},
       "fr": {"h": "Étapes suivantes, chacune sur sa page", "lead": "Ces enregistrements ne sont pas recalculés par cette révision. Chacun garde sa version enregistrée ; ouvrez-le pour prévisualiser et enregistrer une nouvelle version à partir du nouveau document.",
              "HOLDINGS_RELOAD": "recharger les avoirs {r} depuis le nouveau document (aperçu de la différence)", "LINK_RECHECK": "revérifier le lien d’entreprise {r} dans le nouveau document"}}


def handoffs_html(desk, lang, pid, pv) -> str:
    """R03-39 wc (T9/T10): links from HOLDINGS_RELOAD_REQUIRED and stale company links to their reload / recheck previews (read-only). A link
    is sent to the new document only when its quotation sits in the revised document; otherwise the recheck page chooses (holdings changed)."""
    hs = SR.handoffs(pv); st = R.ResearchStore(desk.root); old = (pv.get("root") or {}).get("old_document")
    for h in hs:
        if h["action"] == "LINK_RECHECK":
            try:
                b = st.get(h["record"], h["revision"])["body"]
            except DeltaRefusal:
                b = {}
            if (((b.get("condition") or {}).get("statement")) or {}).get("doc_sha256") != old:
                h["new_document"] = None
    if not hs:
        return ""
    W_ = HO["fr" if lang == "fr" else "en"]
    def ln(h):
        if h["action"] == "HOLDINGS_RELOAD":
            return V.a("/project/holdings", lang, W_["HOLDINGS_RELOAD"].format(r=h["record"]), pid=pid, act="reload", rec=h["record"], sha=h["new_document"] or "", go="1")
        return V.a("/project/etf", lang, W_["LINK_RECHECK"].format(r=h["record"]), pid=pid, act="recheck", rec=h["record"], sha=h["new_document"] or "")
    return (f'<section data-handoffs="{len(hs)}"><h3>{e(W_["h"])}</h3><p class="mut">{e(W_["lead"])}</p><ul class=c>'
            + "".join(f'<li data-handoff="{e(h["action"])}:{e(h["record"])}">{ln(h)}</li>' for h in hs) + "</ul></section>")


def reresolved_html(lang, pv) -> str:
    rows = [[e(c["key"]), e(c["derived"].get("locator", {}).get("row_label") or ""), f'<span data-new-value="{K.esc_exact(c["derived"]["value"])}">{e(c["derived"]["value"])}</span>', e(f'{c["derived"].get("currency") or "—"} ×{c["derived"].get("scale") or "—"}'),
             e(f'{c["derived"]["locator"].get("table")}/{c["derived"]["locator"].get("row")}/{c["derived"]["locator"].get("col")}'), e(FV.wd(c.get("check_state"), lang))] for c in pv["children"] if c["kind"] == "CITATION_CONTEXT"]
    return K.table(dw("reresolved", lang), [dw("record", lang), dw("row", lang), dw("value", lang), "", "", dw("check", lang)], rows, numeric_from=2) if rows else ""


QD = {"en": {"br_h": "Period bridges recomputed on the new document", "br": "Bridge", "eq_old": "Before", "eq_new": "After (preview)", "q_h": "Questions that use these bridges as a derived amount (not written by this revision)",
              "q_note": "These questions are listed with their path and the result they would have with the revised bridge. Saving this revision does not change them: after it is saved, open each question and preview a new version with the revised bridge (the saved version stays as it is). This revision is atomic for research records only, not for the whole project.",
              "q_saved": "saved", "q_prev": "with the revised bridge", "mention": "Mentions only (no typed reference; impact unknown)", "ns": "Question journal lines that cannot be read"},
      "fr": {"br_h": "Ponts entre périodes recalculés sur le nouveau document", "br": "Pont", "eq_old": "Avant", "eq_new": "Après (aperçu)", "q_h": "Questions qui utilisent ces ponts comme montant dérivé (non modifiées par cette révision)",
              "q_note": "Ces questions sont listées avec leur chemin et le résultat qu'elles auraient avec le pont révisé. Enregistrer cette révision ne les modifie pas : ensuite, ouvrez chaque question et prévisualisez une nouvelle version avec le pont révisé (la version enregistrée reste telle quelle). Cette révision est atomique pour les dossiers de recherche seulement, pas pour tout le projet.",
              "q_saved": "enregistré", "q_prev": "avec le pont révisé", "mention": "Mentions seulement (aucune référence typée ; impact inconnu)", "ns": "Lignes illisibles du journal des questions"}}


def bridges_html(lang, pv) -> str:
    """R03-30 W03 a: bridge children of this preview (old → new equation)."""
    t_ = QD["fr" if lang == "fr" else "en"]; rows = [[e(c["predecessor"]["id"] + "@" + str(c["predecessor"]["rev"])), f'<span data-bridge-old="{e(c["old"]["value"])}">{e(c["old"]["equation"] or "")}</span>', f'<span data-bridge-new="{e(c["new"]["value"])}">{e(c["new"]["equation"] or "")}</span>'] for c in pv.get("children") or [] if c["kind"] == "BRIDGE"]
    return K.table(t_["br_h"], [t_["br"], t_["eq_old"], t_["eq_new"]], rows, numeric_from=9) if rows else ""


def questions_html(lang, pv) -> str:
    """R03-30 W03 a: typed question dependents (with path and preview result), mentions and unreadable journal lines."""
    qd = pv.get("question_dependents")
    if not qd or not (qd["typed"] or qd["mentions"] or qd["not_scannable"]):
        return ""
    t_ = QD["fr" if lang == "fr" else "en"]; fmt = lambda r: f'{r.get("state")} · {r.get("amount")} · {r.get("paid_at_due")}/{r.get("unpaid_at_due")}' if r else "—"
    out = [f'<section data-question-dependents="{len(qd["typed"])}"><h3>{e(t_["q_h"])}</h3><p class="mut">{e(t_["q_note"])}</p><ul class=c>']
    for r in qd["typed"]:
        out.append(f'<li data-qdep="{e(r["thesis_id"])}@{e(str(r["version"]))}" data-qdep-disp="{e(r["disposition"])}" data-qdep-old="{e((r.get("saved_result") or {}).get("state") or "")}:{e(str((r.get("saved_result") or {}).get("unpaid_at_due")))}" data-qdep-new="{e((r.get("preview_result") or {}).get("state") or "")}:{e(str((r.get("preview_result") or {}).get("unpaid_at_due")))}">'
                   f'{e(r["thesis_id"])} v{e(str(r["version"]))} {e(r["receipt"])} — {e(" → ".join(r["path"]))}<br>{e(t_["q_saved"])}: {e(fmt(r.get("saved_result")))} · {e(t_["q_prev"])}: {e(fmt(r.get("preview_result")))}</li>')
    out.append("</ul>")
    if qd["mentions"]:
        out.append(f'<p>{e(t_["mention"])}</p><ul class=c>' + "".join(f'<li data-qmention="{e(m["thesis_id"])}@{e(str(m["version"]))}">{e(m["thesis_id"])} v{e(str(m["version"]))} — {e(", ".join(m["references"]))}</li>' for m in qd["mentions"]) + "</ul>")
    if qd["not_scannable"]:
        out.append(f'<p>{e(t_["ns"])}: {e(", ".join(str(x["line"]) for x in qd["not_scannable"]))}</p>')
    return "".join(out) + "</section>"


def preview_html(lang, pv, desk=None) -> str:
    from v9.delta import pubevidence as PE
    d = pv["diff"]; inv = pv["impact"]; out = []
    out.append(f'<p data-class="{e(d["class"])}"><strong>{e(t("class", lang))}{_colon(lang)}</strong> {e(wd(d["class"], lang))}</p><p data-support="{e(d["support"])}"><strong>{e(t("support", lang))}{_colon(lang)}</strong> {e(wd(d["support"], lang))}</p>')
    out.append(documents_html(lang, pv.get("documents"), pv.get("save_blocked"), desk=desk, periods=periods(desk, pv) if desk is not None else None))   # R03-38 W05; R03-40 wd
    out.append(PE.decision_html(lang, pv))                                                               # R03-40 wd: the engine's save decision at this cutoff
    from v9.delta.etf_view import human
    show = lambda x: "—" if x is None else human(x if isinstance(x, str) else json.dumps(x, ensure_ascii=False), lang)
    rows = [[e(FIELDS["fr" if lang == "fr" else "en"].get(k, k)), e(show(v["old"])), e(show(v["new"])), f'<span data-field="{e(k)}" data-field-state="{e(v["state"])}">{e(wd(v["state"], lang))}</span>'] for k, v in d["fields"].items() if v["state"] != "NOT_STATED"]
    if rows:                                                                                            # R03-38 W05: a document revision has no field table (each context carries its own)
        out.append(K.table(t("diff", lang), [t("field", lang), t("was", lang), t("now", lang), t("state", lang)], rows, numeric_from=9))
    sep, fr_detail = ("\u00a0: ", "rien n’est converti\u00a0; le contexte du brouillon dépendant doit être revérifié") if lang == "fr" else (": ", None)   # R03-42 wc: French typography
    for c in d["conflicts"]:
        out.append(f'<p class="flash" data-conflict="{e(c["field"])}">{e(FIELDS["fr" if lang == "fr" else "en"].get(c["field"], c["field"]))}{sep}{e(fr_detail or c["detail"])}</p>')
    if d.get("availability"):
        out.append(f'<p data-avail-new="{e(d["availability"]["new"]["state"])}">{e(t("avail", lang))}{_colon(lang)} {e(wd((d["availability"].get("old") or {}).get("state", "UNKNOWN"), lang))} → {e(wd(d["availability"]["new"]["state"], lang))}</p>')
    out.append(categories_html(lang, pv.get("by_category")))                                         # R03-38 W05
    out.append(f'<section><h3>{e(t("graph", lang))}</h3><ul class=c>' + ("".join(f'<li data-graph="{e(k)}">{e(k)} ({e(kd(v["kind"], lang))}, v{e(v["rev"])}) — {e(t("path", lang))}{_colon(lang)} {e(" → ".join(v["path"]))}</li>' for k, v in inv["graph_dependents"].items()) or f'<li>{e(t("none", lang))}</li>') + "</ul></section>")
    out.append(f'<section><h3>{e(t("unknown", lang))}</h3><ul class=c>' + ("".join(f'<li data-unknown="{e(k)}">{e(k)} ({e(kd(v["kind"], lang))}) — {e(", ".join(v["references"]))}</li>' for k, v in inv["impact_unknown"].items()) or f'<li>{e(t("none", lang))}</li>') + "</ul></section>")
    if inv["not_scannable"]:
        out.append(f'<section><h3>{e(t("ns", lang))}</h3><ul class=c>' + "".join(f'<li data-ns="{e(x["id"])}">{e(x["id"])}</li>' for x in inv["not_scannable"]) + "</ul></section>")
    out.append(f'<p data-all-updated="{str(inv["all_updated_claim"]).lower()}">{e(t("all_updated", lang) if inv["all_updated_claim"] else t("not_all", lang))}' + (" — " + ", ".join(e(wd(g, lang)) for g in inv["completeness_gaps"]) if inv["completeness_gaps"] else "") + "</p>")
    rr = [[e(f'{x["plan"]["id"]} v{x["plan"]["revision"]}'), e(FV.wd(x["old"]["claim"], lang)), f'<span data-recalc="{e(x["status"])}" data-new-claim="{e(x["new"]["claim"])}">{e(FV.wd(x["new"]["claim"], lang))} ({e(wd(x["status"], lang))})</span>',
           e(", ".join(f"{k} {FV.num(v, lang)}" for k, v in (x["old"].get("paid") or {}).items())) + " → " + e(", ".join(f"{k} {FV.num(v, lang)}" for k, v in (x["new"].get("paid") or {}).items())),
           f'<span data-end-cash-old="{e(x["old"].get("end_cash") or "")}" data-end-cash-new="{e(x["new"].get("end_cash") or "")}">{FV.num(x["old"].get("end_cash"), lang) if x["old"].get("end_cash") is not None else "—"} → {FV.num(x["new"].get("end_cash"), lang) if x["new"].get("end_cash") is not None else "—"}</span>'] for x in pv["recalculated"]]
    out.append(K.table(t("recalc", lang), [t("plan", lang), t("claim_old", lang), t("claim_new", lang), dw("paid", lang), dw("end_cash", lang)], rr, numeric_from=3) if rr else f'<p>{e(t("recalc", lang))}{_colon(lang)} {e(t("none", lang))}</p>')
    out.append(bridges_html(lang, pv)); out.append(questions_html(lang, pv))
    out.append(reresolved_html(lang, pv)); out.append(partition_html(lang, pv["partition"], pv["manifest"]))
    out.append(FV.tech(lang, f'<pre style="white-space:pre-wrap;overflow-wrap:anywhere">{e(json.dumps({"logical_request": pv["logical_request"], "dependencies": pv["dependencies"], "class": d["class"], "manifest": pv["manifest"]}, indent=1, ensure_ascii=False))}</pre>'))
    return "".join(out)


def v_revisions(desk, lang, q, csrf, flash=None):
    from v9.delta import pubevidence as PE
    rec = V._pid(desk, q); pid = rec["id"]; st = R.ResearchStore(desk.root)
    out = [f'<h1>{e(t("h", lang))}</h1><p>{e(t("lead", lang))}</p>', V._isolated_note(desk, lang), _nav(lang, pid), f'<p class="banner">{e(t("draft", lang))}</p>']
    opts = _assoc_versions(desk)
    pr = V.q1(q, "proposal")
    if pr:
        p_ = st.get(pr); b = p_["body"]
        def clink(c):
            k = c.get("kind") or st.get(c["id"])["kind"]
            if k == "FUNDING_PLAN":
                return V.a("/project/funding", lang, f'{c["id"]} v{c["revision"]}', pid=pid, plan=c["id"])
            if k == "NOTE":
                pb = st.get(c["id"])["body"].get("plan") or {}; return V.a("/project/funding", lang, f'{c["id"]} v{c["revision"]}', pid=pid, plan=pb.get("id"), rev=pb.get("rev"), fpm="brief")
            return e(f'{c["id"]} v{c["revision"]} ({kd(k, lang)})')
        out.append(f'<section data-proposal="{e(p_["id"])}"><h2>{e(t("saved", lang))}{_colon(lang)} {e(p_["name"])}</h2><p data-class="{e((b.get("diff") or {}).get("class"))}">{e(t("class", lang))}{_colon(lang)} {e(wd((b.get("diff") or {}).get("class"), lang))}</p>'
                   f'<p>{e(t("children", lang))}{_colon(lang)} ' + (", ".join(f'<span data-child-kind="{e(c.get("kind") or "")}">{clink(c)}</span>' for c in b["children"]) or e(t("none", lang))) + "</p>"
                   f'<p data-all-updated="{str(b["impact"]["all_updated_claim"]).lower()}">{e(t("all_updated", lang) if b["impact"]["all_updated_claim"] else t("not_all", lang))}</p><ul class=c>' + "".join(f'<li data-unresolved="{e(u["id"])}">{e(u["id"])} — {e(dw(u.get("disposition") or "", lang))}</li>' for u in b["unresolved"]) + "</ul>"
                   + PE.saved_html(lang, b) + (partition_html(lang, b["partition"], b["manifest"]) if b.get("partition") else "") + handoffs_html(desk, lang, pid, b) + "</section>")
    inc = SR.incomplete(desk)
    if inc:
        items = []
        for b in inc:
            c = b.get("content") or {}; rt = b.get("root") or {}
            if rt.get("mode") == "DOCUMENT":
                link = V.a("/project/revisions", lang, t("resume", lang), pid=pid, mode="doc", doc_old=rt["old_document"], doc_new=rt["new_document"], cutoff=(c.get("cutoff") or {}).get("date") or "", go="1")
            elif rt.get("mode") == "ASSOCIATION" or c.get("old"):
                o_, n_ = (rt.get("old") or c.get("old")), (rt.get("new") or c.get("new"))
                link = V.a("/project/revisions", lang, t("resume", lang), pid=pid, old=f'{o_["id"]}@{o_["rev"]}', new=f'{n_["id"]}@{n_["rev"]}', cutoff=(c.get("cutoff") or {}).get("date") or "", go="1")
            else:
                link = ""
            items.append(f'<li data-incomplete="{e(b["txn"])}">{e(b["txn"])} — {link} ' + V.fm("/project/revisions/recover", lang, V.hid("pid", pid) + V.hid("txn", b["txn"]), csrf, button=t("quarantine", lang)) + "</li>")
        out.append(f'<section><h2>{e(t("incomplete", lang))}</h2><ul class=c>{"".join(items)}</ul></section>')
    docs_old, docs_new = _docs(desk, pid, lang)
    if docs_old:
        dsel = lambda name, cur, opts_: f'<select name="{name}">' + "".join(f'<option value="{K.esc_exact(v)}"{" selected" if v == cur else ""}>{e(lb)}</option>' for v, lb in opts_) + "</select>"
        do, dn = V.q1(q, "doc_old") or docs_old[0][0], V.q1(q, "doc_new") or next((v for v, _ in docs_new if v != (V.q1(q, "doc_old") or docs_old[0][0])), docs_new[0][0])
        out.append(f'<section><h2>{e(dw("doc_h", lang))}</h2>' + V.fm("/project/revisions", lang, V.hid("pid", pid) + V.hid("go", "1") + V.hid("mode", "doc") + f'<label>{e(dw("doc_old", lang))}{dsel("doc_old", do, docs_old)}</label><label>{e(dw("doc_new", lang))}{dsel("doc_new", dn, docs_new)}</label><label>{e(t("cutoff", lang))}<input type="date" name="cutoff" value="{K.esc_exact(V.q1(q, "cutoff"))}"></label>', csrf, button=dw("doc_preview", lang), method="get") + "</section>")
        out.append(arrivals_html(desk, lang, pid, docs_old))                                                  # R03-38 W05: a changed source arrives here
        if V.q1(q, "go") and V.q1(q, "mode") == "doc":
            try:
                pv = SR.preview_document(desk, do, dn, project=pid, cutoff=_cutoff(q))
            except DeltaRefusal as exc:                                                                       # R03-38 W05: an unchanged or unverifiable document is explained here
                pv = None; out.append(f'<section data-preview="0" data-mode="doc" data-refused="{e(exc.code)}"><h2>{e(dc("noprev", lang))}</h2><p class="flash" role="alert">{e(refusal(exc, lang))}</p>'
                                      + documents_html(lang, SR.documents_section(desk, do, dn, _cutoff(q)), desk=desk) + "</section>")
            if pv is not None:
                save = (f'<form method="post" action="{e(K.href("/project/revisions/save", lang, {}))}">{V.hid("csrf", csrf)}{V.hid("pid", pid)}{V.hid("mode", "doc")}{V.hid("doc_old", do)}{V.hid("doc_new", dn)}{V.hid("cutoff", V.q1(q, "cutoff"))}{V.hid("token", pv["logical_request"])}'
                        f'<button>{e(t("save", lang))}</button> {V.a("/project/revisions", lang, t("cancel", lang), pid=pid)}</form>') if not pv.get("save_blocked") else f'<p data-save-offered="0">{V.a("/project/revisions", lang, t("cancel", lang), pid=pid)}</p>'
                out.append(f'<section data-preview="1" data-mode="doc"><h2>{e(t("preview", lang))}</h2>{preview_html(lang, pv, desk)}{handoffs_html(desk, lang, pid, pv)}{save}</section>')
    if not opts:
        out.append(f'<p>{e(t("no_assoc", lang))}</p>'); return FV.shell(lang, t("h", lang), "".join(out) + FV._back(lang, pid), q, flash=flash)
    out.append(f'<h2>{e(dw("assoc_h", lang))}</h2>')
    sel = lambda name, cur: f'<select name="{name}">' + "".join(f'<option value="{K.esc_exact(v)}"{" selected" if v == cur else ""}>{e(lb)}</option>' for v, lb in opts) + "</select>"
    old_v, new_v = V.q1(q, "old") or opts[0][0], V.q1(q, "new") or opts[-1][0]
    out.append(V.fm("/project/revisions", lang, V.hid("pid", pid) + V.hid("go", "1") + f'<label>{e(t("old", lang))}{sel("old", old_v)}</label><label>{e(t("new", lang))}{sel("new", new_v)}</label><label>{e(t("cutoff", lang))}<input type="date" name="cutoff" value="{K.esc_exact(V.q1(q, "cutoff"))}"></label>', csrf, button=t("preview", lang), method="get"))
    if V.q1(q, "go") and V.q1(q, "mode") != "doc":
        try:
            pv = SR.preview(desk, _get(desk, old_v), _get(desk, new_v), cutoff=_cutoff(q), project=pid)
        except DeltaRefusal as exc:                                                                           # R0338-IR-05: an unchanged association is explained here, nothing to save
            if exc.code != "SRCREV_NO_CHANGE":
                raise
            out.append(f'<section data-preview="0" data-mode="assoc" data-refused="{e(exc.code)}"><h2>{e(dc("noprev", lang))}</h2><p class="flash" role="alert">{e(refusal(exc, lang))}</p><p data-save-offered="0">{V.a("/project/revisions", lang, t("cancel", lang), pid=pid)}</p></section>')
            pv = None
    if V.q1(q, "go") and V.q1(q, "mode") != "doc" and pv is not None:
        save = (f'<form method="post" action="{e(K.href("/project/revisions/save", lang, {}))}">{V.hid("csrf", csrf)}{V.hid("pid", pid)}{V.hid("old", old_v)}{V.hid("new", new_v)}{V.hid("cutoff", V.q1(q, "cutoff"))}{V.hid("token", pv["logical_request"])}'
                f'<button>{e(t("save", lang))}</button> {V.a("/project/revisions", lang, t("cancel", lang), pid=pid)}</form>') if not pv.get("save_blocked") else f'<p data-save-offered="0">{V.a("/project/revisions", lang, t("cancel", lang), pid=pid)}</p>'
        out.append(f'<section data-preview="1"><h2>{e(t("preview", lang))}</h2>{preview_html(lang, pv, desk)}{save}</section>')
    props = [p_ for p_ in st.current("SOURCE_REVISION") if p_["body"].get("project") == pid]
    if props:
        out.append(f'<section><h2>{e(t("proposals", lang))}</h2><ul class=c>' + "".join(f'<li>{V.a("/project/revisions", lang, p_["name"], pid=pid, proposal=p_["id"])}</li>' for p_ in props) + "</ul></section>")
    return FV.shell(lang, t("h", lang), "".join(out) + FV._back(lang, pid), q, flash=flash)


def _sens_spec(plan):
    s = plan.get("sensitivity") or {}
    return [(a["name"], a["values"]) for a in s.get("axes") or []], s


# ---------------------------------------------------------------- R03-27 W02: declared domain, cursor binding, exclusions, witness
T["en"].update({"obl1": "obligation", "pool": "pool", "decl_h": "Declare the conditions to test", "decl_lead": "Each line is either a yes/no condition that includes listed actions only when it is true, or a short list of amounts that sets one field of one listed action. Nothing runs until you press Test. Saving the declaration makes a new version of the plan; the old version and its runs are kept.",
                "decl_change": "Change the declared conditions", "decl_name": "Name", "decl_kind": "Kind", "BOOL": "yes/no condition (false, then true)", "VALUES": "list of amounts", "decl_values": "Amounts (separated by ;)", "decl_inc": "Actions included only when true (ids separated by ;)",
                "decl_set": "Action whose amount is set", "decl_field": "Field", "decl_preview": "Preview the declaration", "decl_save": "Save the declaration (new plan version)", "decl_actions": "Listed actions of this plan version",
                "before": "Domain to test (shown before anything runs)", "total": "combinations in total", "order_w": "Order: lexicographic, the last condition changes fastest.", "capped": "At most {cap} are tested per press; the rest stay listed as not tested.",
                "held": "Plan inputs held fixed (with their origin)", "excluded_h": "Impossible combinations (excluded: not tested financial cases)", "fin": "tested financial cases", "excl_n": "impossible (excluded)", "unt_n": "not tested",
                "stale_run": "This saved run cannot continue: {why}. Nothing was merged and nothing was saved.", "restart": "Test from the start on the current version", "saved_run": "Saved run {id} (plan {plan} version {rev}): {n} of {total} combinations evaluated.",
                "w_link": "witness", "w_h": "Witness of one tested combination", "w_first": "First obligation not paid when due", "w_none": "every listed obligation is paid when due in this combination", "w_replay": "Forward recalculation from the pinned plan version",
                "w_run": "Saved run", "w_plan": "Plan version", "w_def": "Enumeration", "w_combo": "Combination", "w_index": "position {i} of {total}", "w_act": "Actions in this variant", "w_in": "included", "w_out": "not included", "w_setv": "{field} set to {v}",
                "w_obl": "Listed obligations in this variant", "w_newer": "A newer version of this plan exists; this witness replays the version it was computed on.", "due": "due", "amount": "amount", "state": "state", "origin": "origin", "item": "item", "kind_c": "kind", "date": "date",
                "SENS_SPEC": "The declaration is not valid", "excl_reason": "reason"})
T["fr"].update({"obl1": "obligation", "pool": "réserve", "decl_h": "Déclarer les conditions à tester", "decl_lead": "Chaque ligne est soit une condition oui/non qui n'inclut des actions listées que lorsqu'elle est vraie, soit une courte liste de montants qui fixe un champ d'une action listée. Rien ne s'exécute avant d'appuyer sur Tester. Enregistrer la déclaration crée une nouvelle version du plan ; l'ancienne version et ses passages sont conservés.",
                "decl_change": "Modifier les conditions déclarées", "decl_name": "Nom", "decl_kind": "Type", "BOOL": "condition oui/non (faux, puis vrai)", "VALUES": "liste de montants", "decl_values": "Montants (séparés par ;)", "decl_inc": "Actions incluses seulement si vrai (identifiants séparés par ;)",
                "decl_set": "Action dont le montant est fixé", "decl_field": "Champ", "decl_preview": "Prévisualiser la déclaration", "decl_save": "Enregistrer la déclaration (nouvelle version du plan)", "decl_actions": "Actions listées de cette version du plan",
                "before": "Domaine à tester (affiché avant toute exécution)", "total": "combinaisons au total", "order_w": "Ordre : lexicographique, la dernière condition varie le plus vite.", "capped": "Au plus {cap} sont testées par appui ; les autres restent listées comme non testées.",
                "held": "Données du plan maintenues fixes (avec leur origine)", "excluded_h": "Combinaisons impossibles (exclues : ce ne sont pas des cas financiers testés)", "fin": "cas financiers testés", "excl_n": "impossibles (exclues)", "unt_n": "non testées",
                "stale_run": "Ce passage enregistré ne peut pas continuer : {why}. Rien n'a été fusionné ni enregistré.", "restart": "Tester depuis le début sur la version actuelle", "saved_run": "Passage enregistré {id} (plan {plan} version {rev}) : {n} combinaisons évaluées sur {total}.",
                "w_link": "témoin", "w_h": "Témoin d'une combinaison testée", "w_first": "Première obligation non payée à l'échéance", "w_none": "chaque obligation listée est payée à l'échéance dans cette combinaison", "w_replay": "Recalcul direct depuis la version épinglée du plan",
                "w_run": "Passage enregistré", "w_plan": "Version du plan", "w_def": "Énumération", "w_combo": "Combinaison", "w_index": "position {i} sur {total}", "w_act": "Actions de cette variante", "w_in": "incluse", "w_out": "non incluse", "w_setv": "{field} fixé à {v}",
                "w_obl": "Obligations listées de cette variante", "w_newer": "Une version plus récente de ce plan existe ; ce témoin rejoue la version sur laquelle il a été calculé.", "due": "échéance", "amount": "montant", "state": "état", "origin": "origine", "item": "élément", "kind_c": "type", "date": "date",
                "SENS_SPEC": "La déclaration n'est pas valide", "excl_reason": "motif"})
REFUSALS_FR.update({"SENS_SPEC": "La déclaration n'est pas valide (conditions, montants ou actions). Rien n'a été enregistré ni exécuté.", "SENS_STALE_CURSOR": "Ce passage enregistré appartient à une autre version du plan ou à un autre domaine ; rien n'a été fusionné ni enregistré. Testez depuis le début."})
FIELD_W = {"en": {"gross": "gross amount", "amount": "amount", "fee.amount": "fee"}, "fr": {"gross": "montant brut", "amount": "montant", "fee.amount": "frais"}}


def _c(lang):
    return " :" if lang == "fr" else ":"


def _fmt_v(v, lang):
    if isinstance(v, bool):
        return ("vrai" if v else "faux") if lang == "fr" else ("true" if v else "false")
    return FV.num(v, lang)


def _combo_txt(c, lang):
    return ", ".join(f"{k}={_fmt_v(v, lang)}" for k, v in c.items())


def _decl_from_q(q, lang):
    """The declaration the form describes (rows ax1..ax4). Amounts are parsed under the page's locale rule."""
    axes, inc, sets = [], {}, []
    for i in range(1, SR.SENS_MAX_AXES + 1):
        nm = V.q1(q, f"ax{i}_name").strip()
        if not nm:
            continue
        if (V.q1(q, f"ax{i}_kind") or "BOOL") == "BOOL":
            axes.append({"name": nm, "values": [False, True]})
            for aid in [x.strip() for x in V.q1(q, f"ax{i}_inc").split(";") if x.strip()]:
                inc.setdefault(aid, []).append(nm)
        else:
            vals = []
            for x in [x.strip() for x in V.q1(q, f"ax{i}_values").split(";") if x.strip()]:
                try:
                    vals.append(str(F.parse_amount(x, lang)))
                except DeltaRefusal:
                    raise DeltaRefusal("SENS_SPEC", f"{nm}: {x!r} is not an amount") from None
            axes.append({"name": nm, "values": vals}); sets.append({"action": V.q1(q, f"ax{i}_set").strip(), "field": V.q1(q, f"ax{i}_field") or "gross", "axis": nm})
    spec = {"axes": axes}
    if inc:
        spec["include"] = inc
    if sets:
        spec["set"] = sets
    return spec


def _decl_to_q(spec, lang):
    out = {}; inc = spec.get("include") or {}; sets = {s_["axis"]: s_ for s_ in spec.get("set") or []}
    for i, a in enumerate(spec.get("axes") or [], 1):
        out[f"ax{i}_name"] = a["name"]
        if a["values"] == [False, True]:
            out[f"ax{i}_kind"] = "BOOL"; out[f"ax{i}_inc"] = "; ".join(aid for aid, cs in inc.items() if a["name"] in cs)
        else:
            out[f"ax{i}_kind"] = "VALUES"; out[f"ax{i}_values"] = "; ".join(FV.num(v, lang) for v in a["values"])
            s_ = sets.get(a["name"]) or {}; out[f"ax{i}_set"] = s_.get("action", ""); out[f"ax{i}_field"] = s_.get("field", "gross")
    return out


def _decl_summary(lang, spec, cap=None):
    """Plain description of the declared domain, total and order (shown before anything runs)."""
    inc = spec.get("include") or {}; sets = spec.get("set") or []; total = 1; li = []
    for a in spec.get("axes") or []:
        total *= len(a["values"])
        if a["values"] == [False, True]:
            acts = [aid for aid, cs in inc.items() if a["name"] in cs]
            li.append(f'<li data-axis="{e(a["name"])}" data-axis-kind="BOOL">{e(a["name"])} ∈ {{{e(_fmt_v(False, lang))}, {e(_fmt_v(True, lang))}}} — {e(t("decl_inc", lang).split(" (")[0])}{_c(lang)} {e(", ".join(acts) or "—")}</li>')
        else:
            s_ = next((x for x in sets if x["axis"] == a["name"]), {})
            li.append(f'<li data-axis="{e(a["name"])}" data-axis-kind="VALUES" data-values="{e(json.dumps(a["values"]))}">{e(a["name"])} ∈ {{{e(", ".join(FV.num(v, lang) for v in a["values"]))}}} — {e(t("w_setv", lang).format(field=s_.get("action", "?") + " " + FIELD_W["fr" if lang == "fr" else "en"].get(s_.get("field"), s_.get("field") or "?"), v=a["name"]))}</li>')
    capline = f' {e(t("capped", lang).format(cap=cap))}' if cap else ""
    return f'<ul class=c>{"".join(li)}</ul><p data-total="{total}">{total} {e(t("total", lang))}. {e(t("order_w", lang))}{capline}</p>'


def _held_html(lang, body):
    """The inputs the enumeration holds fixed, each with its origin (opening pools, facilities, actions, obligations)."""
    rows = []
    for p_ in (body.get("opening") or {}).get("pools") or []:
        rows.append([e(p_.get("key")), e(t("pool", lang)), e((body.get("opening") or {}).get("as_of") or ""), FV.num(p_.get("amount"), lang), e(p_.get("permitted_uses") or ""), e(p_.get("origin") or "")])
    for f_ in body.get("facilities") or []:
        rows.append([e(f_.get("id")), e(f_.get("kind")), "", FV.num(f_.get("capacity"), lang), e("capacity (not cash)" if lang != "fr" else "capacité (pas de la trésorerie)"), e(f_.get("origin") or "")])
    for a in body.get("actions") or []:
        rows.append([e(a.get("id")), e(a.get("kind")), e(a.get("date") or ""), FV.num(a.get("gross") or a.get("amount"), lang), e(a.get("timing") or ""), e(a.get("origin") or "")])
    for o in body.get("obligations") or []:
        rows.append([e(o.get("id")), e(t("obl1", lang)), e(o.get("date") or ""), FV.num(o.get("amount"), lang), e((o.get("context_ref") or {}).get("id") or ""), e(o.get("origin") or "")])
    return K.table(t("held", lang), [t("item", lang), t("kind_c", lang), t("date", lang), t("amount", lang), "", t("origin", lang)], rows, numeric_from=3)


def _witness_html(desk, lang, pid, run_rec, idx):
    """R03-27 W02 b: one tested combination of a saved run, recomputed now from the plan version the run was computed on."""
    st = R.ResearchStore(desk.root); b = run_rec["body"]; prec = st.get(b["plan"]["id"], b["plan"]["revision"]); body = F.plan_body(prec); axes, spec = _sens_spec(body)
    row = next((x for x in b.get("tested") or [] if x["index"] == idx), None)
    if row is None:
        return f'<p class="flash" role="alert">{e(t("untested", lang))}{_c(lang)} {idx}</p>'
    variant = SR.apply_spec(spec)(json.loads(json.dumps(body)), row["combo"])
    out = [f'<section aria-labelledby="wh"><h2 id="wh">{e(t("w_h", lang))}</h2>',
           f'<dl><dt>{e(t("w_run", lang))}</dt><dd data-w-run="{e(run_rec["id"])}">{e(run_rec["id"])}</dd><dt>{e(t("w_plan", lang))}</dt><dd data-w-plan="{e(prec["id"])}@{prec["revision"]}">{e(prec["id"])} v{prec["revision"]} — {e(prec["name"])}</dd>',
           f'<dt>{e(t("w_def", lang))}</dt><dd>{_decl_summary(lang, spec)}<span data-w-index="{idx}">{e(t("w_index", lang).format(i=idx + 1, total=b.get("total")))}</span></dd>',
           f'<dt>{e(t("w_combo", lang))}</dt><dd data-w-combo="{e(json.dumps(row["combo"], sort_keys=True))}">{e(_combo_txt(row["combo"], lang))}</dd></dl>']
    if st.history(prec["id"])[-1]["revision"] != prec["revision"]:
        out.append(f'<p data-w-newer="1">{e(t("w_newer", lang))}</p>')
    if "excluded" in row:
        out.append(f'<p data-w-excluded="{e(",".join(row["excluded"]["reason"]))}">{e(t("excl_n", lang))}{_c(lang)} {e("; ".join(row["excluded"]["reason"]))}</p></section>'); return "".join(out)
    ids = {a["id"] for a in variant.get("actions") or []}
    acts = []
    for a in body.get("actions") or []:
        va = next((x for x in variant.get("actions") or [] if x["id"] == a["id"]), None)
        sv = [t("w_setv", lang).format(field=FIELD_W["fr" if lang == "fr" else "en"].get(s_["field"], s_["field"]), v=FV.num(row["combo"][s_["axis"]], lang)) for s_ in spec.get("set") or [] if s_["action"] == a["id"] and va is not None]
        acts.append(f'<li data-w-action="{e(a["id"])}" data-w-included="{1 if a["id"] in ids else 0}">{e(a["id"])} ({e(a.get("kind"))}, {e(a.get("date") or "")}): {e(t("w_in", lang) if a["id"] in ids else t("w_out", lang))}{(" — " + e("; ".join(sv))) if sv else ""}</li>')
    out.append(f'<h3>{e(t("w_act", lang))}</h3><ul class=c>{"".join(acts) or "<li>—</li>"}</ul>')
    res = F.run(variant); s0 = res["scenarios"][0]["outcomes"] if res.get("scenarios") else {}
    vec = {"states": res.get("obligation_states"), "paid": {x["id"]: x["paid"] for x in s0.get("obligations", [])}, "unpaid": {x["id"]: x["unpaid"] for x in s0.get("obligations", [])}, "end_cash": s0.get("end_cash")}
    obls = sorted(variant.get("obligations") or [], key=lambda o: (o.get("date") or "", o["id"])); orows = []; first = None
    for o in obls:
        unpaid = vec["unpaid"].get(o["id"]); stt = (vec["states"] or {}).get(o["id"])
        if first is None and unpaid not in (None, "0") and stt != "PAID":
            first = (o, unpaid)
        orows.append([e(o["id"]), e(o.get("date") or ""), FV.num(o.get("amount"), lang), FV.num(vec["paid"].get(o["id"]), lang), FV.num(unpaid, lang), e(FV.wd(stt, lang) if stt else "—"), e(o.get("origin") or "")])
    out.append(K.table(t("w_obl", lang), [t("item", lang), t("due", lang), t("amount", lang), FV.t("paid", lang), FV.t("unpaid", lang), t("state", lang), t("origin", lang)], orows, numeric_from=2))
    out.append(f'<p data-w-first="{e(first[0]["id"] + "@" + (first[0].get("date") or "") + ":" + str(first[1])) if first else ""}"><strong>{e(t("w_first", lang))}{_c(lang)}</strong> ' + (e(f'{first[0]["id"]} — {first[0].get("date")} — {FV.t("unpaid", lang)} {FV.num(first[1], lang)}') if first else e(t("w_none", lang))) + "</p>")
    rep = "REPRODUCED" if vec == row["outcome"] else "NOT_REPRODUCED"
    rw = {"en": {"REPRODUCED": "reproduced (same inputs, same result)", "NOT_REPRODUCED": "NOT reproduced"}, "fr": {"REPRODUCED": "reproduit (mêmes données, même résultat)", "NOT_REPRODUCED": "NON reproduit"}}["fr" if lang == "fr" else "en"][rep]
    out.append(f'<p data-w-replay="{rep}"><strong>{e(t("w_replay", lang))}{_c(lang)}</strong> {e(rw)} · {e(t("end_cash", lang))} {FV.num(vec["end_cash"], lang)}</p>')
    out.append(_held_html(lang, variant) + "</section>")
    return "".join(out)


def _decl_form(lang, pid, plan_rec, body, q, csrf, flash_spec=None):
    """The declaration form (GET, keeps every field and the language); Preview shows the parsed domain and offers Save (POST)."""
    vals = _decl_to_q(body.get("sensitivity") or {}, lang) if not any(k.startswith("ax") for k in q) else {k: V.q1(q, k) for k in q if k.startswith("ax")}
    acts = [(a["id"], f'{a["id"]} — {a.get("kind")} {a.get("date") or ""} {FV.num(a.get("gross") or a.get("amount"), lang)}') for a in body.get("actions") or []]
    rows = []
    for i in range(1, SR.SENS_MAX_AXES + 1):
        g = lambda k, d="": vals.get(f"ax{i}_{k}", d)
        kind = f'<select name="ax{i}_kind">' + "".join(f'<option value="{k}"{" selected" if g("kind", "BOOL") == k else ""}>{e(t(k, lang))}</option>' for k in ("BOOL", "VALUES")) + "</select>"
        setsel = f'<select name="ax{i}_set"><option value="">—</option>' + "".join(f'<option value="{K.esc_exact(aid)}"{" selected" if g("set") == aid else ""}>{e(aid)}</option>' for aid, _ in acts) + "</select>"
        fld = f'<select name="ax{i}_field">' + "".join(f'<option value="{k}"{" selected" if g("field", "gross") == k else ""}>{e(FIELD_W["fr" if lang == "fr" else "en"][k])}</option>' for k in SR.SENS_FIELDS) + "</select>"
        rows.append(f'<fieldset><legend>{i}</legend><label>{e(t("decl_name", lang))}<input name="ax{i}_name" value="{K.esc_exact(g("name"))}"></label><label>{e(t("decl_kind", lang))}{kind}</label>'
                    f'<label>{e(t("decl_inc", lang))}<input name="ax{i}_inc" value="{K.esc_exact(g("inc"))}"></label><label>{e(t("decl_values", lang))}<input name="ax{i}_values" value="{K.esc_exact(g("values"))}"></label>'
                    f'<label>{e(t("decl_set", lang))}{setsel}</label><label>{e(t("decl_field", lang))}{fld}</label></fieldset>')
    head = f'<section aria-labelledby="dh"><h2 id="dh">{e(t("decl_h", lang))}</h2><p>{e(t("decl_lead", lang))}</p><p>{e(t("decl_actions", lang))}{_c(lang)} ' + (e("; ".join(x for _, x in acts)) or "—") + "</p>"
    form = V.fm("/project/sensitivity", lang, V.hid("pid", pid) + V.hid("plan", plan_rec["id"]) + V.hid("rev", str(plan_rec["revision"])) + V.hid("sdp", "1") + "".join(rows), csrf, button=t("decl_preview", lang), method="prg")
    return head + form + "</section>"


def v_sensitivity(desk, lang, q, csrf, flash=None):
    rec = V._pid(desk, q); pid = rec["id"]; st = R.ResearchStore(desk.root)
    out = [f'<h1>{e(t("sh", lang))}</h1><p>{e(t("slead", lang))}</p>', _nav(lang, pid), f'<p class="banner">{e(t("draft", lang))}</p>']
    plans = [r_ for r_ in st.current("FUNDING_PLAN") if r_["body"].get("project") == pid]
    plan_id = V.q1(q, "plan") or next((r_["id"] for r_ in plans if r_["body"].get("sensitivity")), "")
    capq = V.q1(q, "cap") or "8"
    out.append(V.fm("/project/sensitivity", lang, V.hid("pid", pid) + V.hid("go", "1") + f'<label>{e(FV.t("plans", lang))}<select name="plan">' + "".join(f'<option value="{K.esc_exact(r_["id"])}"{" selected" if r_["id"] == plan_id else ""}>{e(r_["name"])}</option>' for r_ in plans) + f'</select></label><label>{e(t("cap", lang))}<input name="cap" inputmode="numeric" value="{K.esc_exact(capq)}"></label>', csrf, button=t("run", lang), method="prg"))
    if not plan_id:
        return FV.shell(lang, t("sh", lang), "".join(out) + FV._back(lang, pid), q, flash=flash)
    if plan_id not in {r_["id"] for r_ in plans}:                                                       # R0327-SENS-04: an unknown plan id is refused with a page, not a dropped connection
        raise DeltaRefusal("RESEARCH_UNKNOWN", f"{plan_id} is not a funding plan of {pid}")
    run_id = V.q1(q, "run"); w_ = V.q1(q, "w")
    if run_id:
        _rr = st.get(run_id)
        if _rr["kind"] != "SENSITIVITY" or _rr["body"].get("project") != pid:
            raise DeltaRefusal("RESEARCH_UNKNOWN", f"{run_id} is not a saved sensitivity run of {pid}")
    if run_id and w_.isdecimal():                                                                          # the witness view of a saved run (pinned plan version)
        out.append(_witness_html(desk, lang, pid, st.get(run_id), int(w_)))
        out.append(f'<p>{V.a("/project/sensitivity", lang, t("w_run", lang) + " " + run_id, pid=pid, plan=plan_id, run=run_id)}</p>')
        return FV.shell(lang, t("w_h", lang), "".join(out) + FV._back(lang, pid), q, flash=flash)
    r_ = st.history(plan_id)[-1]; body = F.plan_body(r_); axes, spec = _sens_spec(body)
    if V.q1(q, "sd") or V.q1(q, "sdp"):                                                                 # declare / preview the declaration (GET; nothing written)
        prec = st.get(plan_id, int(V.q1(q, "rev"))) if V.q1(q, "rev").isdecimal() else r_; pbody = F.plan_body(prec)
        if V.q1(q, "sdp"):
            try:
                nspec = _decl_from_q(q, lang); SR.validate_spec(pbody, nspec)
                nb = json.loads(json.dumps(pbody)); nb["sensitivity"] = nspec; pv = F.preview(nb, target=prec)
                keep = "".join(V.hid(k, V.q1(q, k)) for k in sorted(q) if k.startswith("ax") and V.q1(q, k))
                out.append(f'<section aria-labelledby="dp"><h2 id="dp">{e(t("decl_preview", lang))}</h2><p>{e(t("before", lang))}</p>{_decl_summary(lang, nspec)}'
                           f'<form method="post" action="{e(K.href("/project/sensitivity/declare", lang, {}))}">{V.hid("csrf", csrf)}{V.hid("pid", pid)}{V.hid("plan", prec["id"])}{V.hid("rev", str(prec["revision"]))}{keep}{V.hid("token", pv["token"])}<button>{e(t("decl_save", lang))}</button></form></section>')
            except DeltaRefusal as exc:
                flash = (t("SENS_SPEC", lang) + ": " if exc.code == "SENS_SPEC" else "") + refusal(exc, lang)
        out.append(_decl_form(lang, pid, prec, pbody, q, csrf))
        return FV.shell(lang, t("sh", lang), "".join(out) + FV._back(lang, pid), q, flash=flash)
    decl_link = f'<p>{V.a("/project/sensitivity", lang, t("decl_change", lang), pid=pid, plan=plan_id, sd="1")}</p>'
    if not axes:
        out.append(f'<p>{e(t("noaxes", lang))}</p>' + decl_link)
        return FV.shell(lang, t("sh", lang), "".join(out) + FV._back(lang, pid), q, flash=flash)
    try:
        SR.validate_spec(body, spec)
    except DeltaRefusal as exc:
        out.append(f'<p class="flash" role="alert" data-spec-invalid="1">{e(t("SENS_SPEC", lang))}{_colon(lang)} {e(refusal(exc, lang))}</p>' + decl_link)
        return FV.shell(lang, t("sh", lang), "".join(out) + FV._back(lang, pid), q, flash=flash)
    cap = max(1, min(SR.MAX_SENS, int(capq) if capq.isdecimal() else 8)); prior, start, replay = None, 0, None
    out.append(f'<section aria-labelledby="bh"><h2 id="bh">{e(t("before", lang))}</h2><p>{e(t("plan", lang))}{_c(lang)} {e(r_["id"])} v{r_["revision"]} — {e(r_["name"])}</p>{_decl_summary(lang, spec, cap)}{_held_html(lang, body)}</section>' + decl_link)
    if not run_id:
        out.append(saved_runs_html(st, lang, pid, plan_id, r_, axes, cap))                                  # R03-44 yd (YD-SENS-RESUME-01): reopen or continue a saved run
    if run_id:
        srec = st.get(run_id); why = SR.run_matches(srec["body"], r_, axes)
        if why:
            out.append(f'<p class="flash" role="alert" data-stale-run="{e(run_id)}">{e(t("stale_run", lang).format(why=why))} {V.a("/project/sensitivity", lang, t("restart", lang), pid=pid, plan=plan_id, cap=str(cap), go="1")}</p>')
            return FV.shell(lang, t("sh", lang), "".join(out) + FV._back(lang, pid), q, flash=flash)
        prior = srec["body"]["tested"]; start = srec["body"]["cursor"]
        again = SR.sensitivity(body, axes, SR.apply_spec(spec), cap=len(prior))
        replay = "MATCH" if [x["outcome"] for x in again["tested"]] == [x["outcome"] for x in prior] else "DIFFERS"
        out.append(f'<p data-saved-run="{e(run_id)}">{e(t("saved_run", lang).format(id=run_id, plan=r_["id"], rev=r_["revision"], n=len(prior), total=srec["body"].get("total")))}</p>')
    if not (V.q1(q, "go") or run_id):
        return FV.shell(lang, t("sh", lang), "".join(out) + FV._back(lang, pid), q, flash=flash)
    res = SR.sensitivity(body, axes, SR.apply_spec(spec), cap=(cap if V.q1(q, "go") else 0) + (len(prior) if prior else 0), start=start, prior=prior)
    excl = set(res["excluded"]); n_fin = len(res["tested"]) - len(excl)
    out.append(f'<p data-counts="{len(res["tested"])}:{n_fin}:{len(excl)}:{len(res["untested"])}">{e(t("axes", lang))}{_c(lang)} ' + "; ".join(f'{e(n)} ∈ {{{", ".join(e(_fmt_v(v, lang)) for v in vs)}}}' for n, vs in axes) + f' — {res["total"]} · {n_fin} {e(t("fin", lang))} · {len(excl)} {e(t("excl_n", lang))} · {len(res["untested"])} {e(t("unt_n", lang))}</p>')
    if replay:
        out.append(f'<p data-prefix-replayed="{replay}">{e(t("prefix", lang))}{_c(lang)} {e("identique" if replay == "MATCH" and lang == "fr" else ("same results" if replay == "MATCH" else replay))}</p>')
    wl = lambda x: (" " + V.a("/project/sensitivity", lang, t("w_link", lang), pid=pid, plan=plan_id, run=run_id, w=str(x["index"]))) if run_id and x["index"] < start else ""
    rows = [[e(_combo_txt(x["combo"], lang)) + wl(x)] + [f'<span data-combo="{e(json.dumps(x["combo"], sort_keys=True))}" data-paid="{e(json.dumps(x["outcome"]["paid"], sort_keys=True))}" data-unpaid="{e(json.dumps(x["outcome"]["unpaid"], sort_keys=True))}">{e("; ".join(str(k) + ": " + str(FV.t("paid", lang)) + " " + str(FV.num(v, lang)) + " / " + str(FV.t("unpaid", lang)) + " " + str(FV.num(x["outcome"]["unpaid"].get(k), lang)) for k, v in x["outcome"]["paid"].items()))}</span>', FV.num(x["outcome"]["end_cash"], lang)]
            for x in res["tested"] if x["index"] not in excl]
    out.append(K.table(t("tested", lang), [t("axes", lang), FV.t("obl", lang), t("end_cash", lang)], rows, numeric_from=2))
    if excl:
        out.append(f'<section><h3>{e(t("excluded_h", lang))} ({len(excl)})</h3><ul class=c>' + "".join(f'<li data-excluded="{e(json.dumps(x["combo"], sort_keys=True))}" data-reason="{e(",".join(x["excluded"]["reason"]))}">{e(_combo_txt(x["combo"], lang))} — {e(t("excl_reason", lang))}{_c(lang)} {e("; ".join(x["excluded"]["reason"]))}</li>' for x in res["tested"] if x["index"] in excl) + "</ul></section>")
    if res["untested"]:
        out.append(f'<section><h3>{e(t("untested", lang))} ({len(res["untested"])})</h3><ul class=c>' + "".join(f'<li data-untested="{e(json.dumps(u, sort_keys=True))}">{e(_combo_txt(u, lang))}</li>' for u in res["untested"]) + "</ul></section>")
        if run_id and not V.q1(q, "go"):
            out.append(V.fm("/project/sensitivity", lang, V.hid("pid", pid) + V.hid("plan", plan_id) + V.hid("run", run_id) + V.hid("cap", str(cap)) + V.hid("go", "1"), csrf, button=t("continue", lang), method="prg"))
    out.append(f'<section><h3>{e(t("matters", lang))}</h3><ul class=c>' + "".join(f'<li data-matters="{e(ax)}" data-general="{e(m["general"])}">{e(ax)}: ' + (", ".join(e(_combo_txt(c, lang)) for c in m["differs_in_tested_context"]) or "—") + f' · {e(t("general", lang))}{_c(lang)} {e(wd(m["general"], lang))}</li>' for ax, m in res["matters"].items()) + "</ul></section>")
    if V.q1(q, "go"):
        out.append(f'<form method="post" action="{e(K.href("/project/sensitivity/save", lang, {}))}">{V.hid("csrf", csrf)}{V.hid("pid", pid)}{V.hid("plan", plan_id)}{V.hid("rev", str(r_["revision"]))}{V.hid("cap", str(cap))}{V.hid("run", run_id or "")}<button>{e(t("save_run", lang))}</button></form>')
    return FV.shell(lang, t("sh", lang), "".join(out) + FV._back(lang, pid), q, flash=flash)


SR_T = {"en": {"h": "Saved runs of this plan", "none": "No saved run of this plan yet: a run is saved with 'Save this run' after testing.",
                "row": "{id} — plan version {rev}: {n} of {total} combinations evaluated, saved {at}", "complete": "complete: every combination was tested",
                "open": "Open", "cont": "Continue: test the remaining combinations", "stale": "cannot continue here: {why}",
                "note": "A saved run keeps the combinations it tested; continuing tests the next ones in the same fixed order on the same plan version and domain. Untested combinations stay unknown."},
         "fr": {"h": "Passages enregistrés de ce plan", "none": "Aucun passage enregistré pour ce plan\u00a0: un passage s’enregistre avec «\u00a0Enregistrer ce passage\u00a0» après un test.",
                "row": "{id} — version {rev} du plan\u00a0: {n} combinaisons évaluées sur {total}, enregistré le {at}", "complete": "complet\u00a0: toutes les combinaisons ont été testées",
                "open": "Ouvrir", "cont": "Continuer\u00a0: tester les combinaisons restantes", "stale": "ne peut pas continuer ici\u00a0: {why}",
                "note": "Un passage enregistré garde les combinaisons qu’il a testées\u00a0; continuer teste les suivantes dans le même ordre fixe, sur la même version du plan et le même domaine. Les combinaisons non testées restent inconnues."}}


def saved_runs_html(st, lang, pid, plan_id, plan_rec, axes, cap) -> str:
    """R03-44 yd (YD-SENS-RESUME-01): the saved runs of this plan, newest first. An incomplete run on the current plan version and
    domain gets a 'continue' link (the existing cursor contract, SR.run_matches); a run on another version or domain is listed with
    the reason it cannot continue. Reads only; nothing is run or saved here."""
    L = "fr" if lang == "fr" else "en"; x = SR_T[L]
    runs = [r for r in st.records("SENSITIVITY") if r["body"].get("project") == pid and (r["body"].get("plan") or {}).get("id") == plan_id]
    runs.sort(key=lambda r: (r.get("created_at") or "", r["id"]), reverse=True)
    if not runs:
        return f'<section data-saved-runs="0"><h2>{e(x["h"])}</h2><p class="mut">{e(x["none"])}</p></section>'
    items = []
    for r in runs[:20]:
        b = r["body"]; n = len(b.get("tested") or []); why = SR.run_matches(b, plan_rec, axes)
        row = e(x["row"].format(id=r["id"], rev=(b.get("plan") or {}).get("revision"), n=n, total=b.get("total"), at=(r.get("created_at") or "")[:19]))
        links = [V.a("/project/sensitivity", lang, x["open"], pid=pid, plan=plan_id, run=r["id"])]
        if b.get("complete"):
            links.append(e(x["complete"]))
        elif why:
            links.append(e(x["stale"].format(why=why)))
        else:
            links.append(V.a("/project/sensitivity", lang, x["cont"], pid=pid, plan=plan_id, run=r["id"], cap=str(cap), go="1"))
        items.append(f'<li data-saved-run-row="{e(r["id"])}" data-complete="{"1" if b.get("complete") else "0"}" data-resume="{"1" if not b.get("complete") and not why else "0"}">{row} · ' + " · ".join(links) + "</li>")
    return f'<section data-saved-runs="{len(runs)}"><h2>{e(x["h"])}</h2><ul class=c>' + "".join(items) + f'</ul><p class="mut">{e(x["note"])}</p></section>'


def post(desk, path, form, multi, lang, csrf):
    pq = {k: [v] for k, v in form.items() if k != "csrf"}
    try:
        rec = P.get(desk, form["pid"]); pid = rec["id"]
        if path == "/project/revisions/save":
            cut = {"date": form["cutoff"], "calendar": "UTC_END_OF_DAY"} if form.get("cutoff") else None
            if form.get("mode") == "doc":
                pv = SR.preview_document(desk, form["doc_old"], form["doc_new"], project=pid, cutoff=cut)
            else:
                pv = SR.preview(desk, _get(desk, form["old"]), _get(desk, form["new"]), cutoff=cut, project=pid)
            if pv["logical_request"] != form.get("token"):
                raise DeltaRefusal("SRCREV_STALE_PREVIEW", "a referenced input changed since the preview; preview again (nothing was written)")
            fault = os.environ.get("YUCLAW_TEST_INTERRUPT_REVISION")                       # verification-only fault injection (documented; off by default)
            label = f'Revision of document {form["doc_old"][:12]} → {form["doc_new"][:12]}' if form.get("mode") == "doc" else f'Revision of {form["old"]} → {form["new"]}'
            res = SR.save(desk, pv, project=pid, name=label, _interrupt=(fault if fault and fault != "after_children" else ("before_commit" if fault == "after_children" else None)))
            st = R.ResearchStore(desk.root); prop = res["proposal"]["id"]
            return ("redirect", K.href("/project/revisions", lang, {"pid": pid, "proposal": prop}))
        if path == "/project/revisions/recover":
            SR.quarantine(desk, form["txn"]); return ("redirect", K.href("/project/revisions", lang, {"pid": pid}))
        if path == "/project/sensitivity/save":
            st = R.ResearchStore(desk.root); r_ = st.get(form["plan"], int(form["rev"]))
            if r_["kind"] != "FUNDING_PLAN" or r_["body"].get("project") != pid:                      # R0327-SENS-04: only a plan of this project
                raise DeltaRefusal("RESEARCH_UNKNOWN", f'{form["plan"]} is not a funding plan of {pid}')
            body = F.plan_body(r_); axes, spec = _sens_spec(body); SR.validate_spec(body, spec)
            prior, start = None, 0
            if form.get("run"):                                                       # R0327-SENS-01: a cursor continues only on its own plan version and domain
                srun = st.get(form["run"])
                if srun["kind"] != "SENSITIVITY" or srun["body"].get("project") != pid:
                    raise DeltaRefusal("RESEARCH_UNKNOWN", f'{form["run"]} is not a saved sensitivity run of {pid}')
                why = SR.run_matches(srun["body"], r_, axes)
                if why:
                    raise DeltaRefusal("SENS_STALE_CURSOR", f"{why}; nothing was merged or saved: test again from the start")
                prior, start = srun["body"]["tested"], srun["body"]["cursor"]
            res = SR.sensitivity(body, axes, SR.apply_spec(spec), cap=int(form.get("cap") or 8) + (len(prior) if prior else 0), start=start, prior=prior)
            s = st.save("SENSITIVITY", {"schema": SR.SENS_SCHEMA, "plan": {"id": r_["id"], "revision": r_["revision"]}, "plan_digest": F.digest(body), "project": pid, **{k: res[k] for k in ("axes", "order", "total", "cap", "cursor", "tested", "untested", "matters", "complete", "excluded")}}, name=f'Sensitivity of {r_["name"]}')
            return ("redirect", K.href("/project/sensitivity", lang, {"pid": pid, "plan": r_["id"], "run": s["id"], "cap": form.get("cap") or "8"}))
        if path == "/project/sensitivity/declare":                                    # R03-27 W02 a: the declared finite domain becomes a new plan version
            st = R.ResearchStore(desk.root); prec = st.get(form["plan"], int(form["rev"]))
            if prec["kind"] != "FUNDING_PLAN" or prec["body"].get("project") != pid:                   # R0327-SENS-04: only a plan of this project
                raise DeltaRefusal("RESEARCH_UNKNOWN", f'{form["plan"]} is not a funding plan of {pid}')
            pbody = F.plan_body(prec)
            fq = {k: [v] for k, v in form.items()}; nspec = _decl_from_q(fq, lang); SR.validate_spec(pbody, nspec)
            nb = json.loads(json.dumps(pbody)); nb["sensitivity"] = nspec
            s = F.save(desk, nb, form.get("token", ""), parent=prec, project=pid, name=prec["name"])
            return ("redirect", K.href("/project/sensitivity", lang, {"pid": pid, "plan": s["id"]}))
        return ("html", 404, b"not found")
    except (DeltaRefusal, ValueError, KeyError) as exc:
        from v9.delta import web as _web
        if _web._stored_fault(exc, form):                                       # R03-39 W02: a damaged stored file, not the user's input: the typed read-failure page
            raise
        msg = refusal(exc, lang) if isinstance(exc, DeltaRefusal) else ("Saisie invalide\u00a0: " if lang == "fr" else "Invalid input: ") + str(exc)
        if not form.get("pid"):
            return ("html", 409, V.shell(lang, "YUCLAW", f'<p class="flash" role="alert" data-refusal="{e(getattr(exc, "code", "") or "INPUT_INVALID")}">{e(msg)}</p>', {}))
        view = v_sensitivity if path.startswith("/project/sensitivity") else v_revisions
        if path == "/project/sensitivity/declare":
            pq["sdp"] = ["1"]; pq.pop("token", None)
        if path == "/project/revisions/save":
            pq["go"] = ["1"]
            pq.pop("token", None)
        try:
            return ("html", 409, view(desk, lang, pq, csrf, flash=msg))
        except (DeltaRefusal, ValueError, KeyError) as exc2:                    # R0327-SENS-04: the page cannot be shown for these ids either: state the refusal only
            if _web._stored_fault(exc2, form):                                  # R03-39 W02: (a malformed id re-rendered is a refusal too, never a 500)
                raise
            return ("html", 409, V.shell(lang, "YUCLAW", f'<p class="flash" role="alert" data-refusal="{e(getattr(exc, "code", "") or "INPUT_INVALID")}">{e(msg)}</p>', {}))


# R03-42 wc: French typography on the revision pages (A09.01/A09.02). The French tables used straight apostrophes and ordinary spaces before
# ':' ';' '!' '?'; contracts.py and the other pages use '’' and a no-break space. Display text only: no stored record, digest or code changes.
WORDS["en"].setdefault("serialized reference without the required graph path", "serialized reference without the required graph path")
WORDS["fr"].setdefault("serialized reference without the required graph path", "mentionné dans un texte, sans chemin de dépendance retracé")


def _fr_typo(s_):
    if not isinstance(s_, str):
        return s_
    s_ = s_.replace("'", "\u2019")
    for p_ in (";", ":", "!", "?"):
        s_ = s_.replace(" " + p_, "\u00a0" + p_)
    return s_


for _tab in (T, WORDS, DISP, DOCW, FIELDS, KINDS, HO, QD, FIELD_W):
    for _k, _v in list((_tab.get("fr") or {}).items()):
        _tab["fr"][_k] = _fr_typo(_v)
for _k, _v in list(REFUSALS_FR.items()):
    REFUSALS_FR[_k] = _fr_typo(_v)
