"""GET /review/proposal/check (R03-37 W06): the page of quotecheck. Reads only: no save, no export, no acceptance, no calculation, no provider setting."""
from __future__ import annotations

import urllib.parse

from v9.delta import claimcheck as CC, desk as K, quotecheck as QC, research as R, routing as RT, source_view as SV

e = K.esc
X = {"en": {
    "title": "Check a proposed quotation", "lead": "Paste a quotation someone or something proposed. This page checks it against the exact archived document version, place and surrounding words it cites. It saves nothing and accepts nothing; a proposal is never a fact.",
    "kind": "What the quotation is about", "source_sha256": "Document version (sha256)", "quote": "Quotation, exactly as printed", "value": "Amount proposed (for a printed amount)", "at": "Cited position in the document text, if the proposal gives one (a number)",
    "before": "Words the proposal says stand just before it", "after": "Words the proposal says stand just after it", "go": "Check", "checks": "Checks", "check": "Check", "res": "Result", "outcome": "Outcome", "why": "Why",
    "DOCUMENT_VERSION": "Document version is in the archive, unchanged", "QUOTE_MATCH": "The exact words are in the document", "CITED_LOCATION": "They are at the cited place", "CONTEXT": "The words around them are as cited", "VALUE_IN_QUOTE": "The amount is printed in the quotation",
    "PASS": "yes", "FAIL": "no", "FOUND_ELSEWHERE": "only somewhere else", "NOT_PROVIDED": "not stated by the proposal", "NOT_RUN": "not checked", "NOT_APPLICABLE": "does not apply",
    "READY_FOR_YOUR_REVIEW": "Ready for your review. It is still a proposal: what the words mean, the period and the unit are for you to judge.", "UNCERTAIN": "Uncertain: something the proposal did not state could not be checked.", "REFUSED": "Refused.", "ABSTAINED": "Nothing was proposed.",
    "PRINTED_AMOUNT": "a printed amount", "EVENT_STATEMENT": "a statement about an event", "SECTION_HEADING": "a section heading", "there": "What the document prints at that place", "n": "The same words appear {n} time(s) in this document.",
    "instr": "The surrounding text looks like an instruction. It is shown as text and changed nothing.", "ex": "Fictional examples (no model, no network)", "ex_l": "Fixed answers about the fictional practice documents, so you can see each outcome.", "by": "Answer from", "open": "Open the archived source at this quotation",
    "nosave": "Saving a checked proposal is not offered: it would need its own authority decision. To use a number, cite its cell from Projects › a document.", "nodoc": "Open this page from a document, or paste its sha256.",
    "right": "right quotation, right place", "wrong_location": "right quotation, wrong place", "wrong_context": "right quotation, other surroundings", "changed_version": "another document version", "missing_context": "surroundings not stated", "instruction_text": "source text with an instruction in it",
    "unsupported_type": "a type this page cannot check", "claims_acceptance": "a proposal that calls itself accepted", "provider_error": "the provider fails",
    "R": {"DOCUMENT_NOT_CITED": "The proposal does not name a document version. Add the sha256 of the document.", "DOCUMENT_NOT_ARCHIVED": "That document version is not in this workspace. Ask for the document version the proposal was made from.", "DOCUMENT_CHANGED": "The archived file no longer matches the cited version. Restore the file, or make a new proposal from the current version.",
          "DOCUMENT_UNREADABLE": "The archived file is missing or cannot be read. Nothing was checked.", "DOCUMENT_FORMAT": "Positions in a PDF cannot be checked here. Use Projects › the document to cite a page.", "QUOTE_MISSING": "The proposal has no quotation.", "QUOTE_NOT_LOCATED": "Those exact words are not in this document.",
          "QUOTE_ELSEWHERE": "The words exist in the document, but not at the cited place. Finding them elsewhere does not support this proposal.", "CONTEXT_DIFFERS": "The words around the quotation are not the ones cited. It may belong to another table, period or currency.", "VALUE_NOT_IN_QUOTE": "The proposed amount is not printed in the quotation.",
          "LOCATION_MISSING": "The proposal does not say which place it means. Add the position, or enough of the words around it.", "CONTEXT_MISSING": "The proposal does not say what stands around the words. Add the words before or after them.", "VALUE_MISSING": "The proposal names no amount.",
          "ROUTE_AUTHORITY": "A proposal cannot declare itself a fact or an approval. Accepting a fact is a separate review step.", "ROUTE_UNSUPPORTED": "This type of statement cannot be checked here. Choose a printed amount, a statement about an event or a section heading; write a forecast or an opinion as an assumption in a question.",
          "PROPOSAL_SCHEMA": "The proposal has fields or values this page does not accept. Nothing was acted on.", "PROVIDER_ERROR": "The provider failed, so there is nothing to check. Its error text is not shown.", "PROVIDER_NO_DOCUMENT": "No fictional document in this workspace fits this example."}},
 "fr": {
    "title": "Vérifier une citation proposée", "lead": "Collez une citation proposée par une personne ou un outil. Cette page la vérifie par rapport à la version exacte du document archivé, à l’endroit et aux mots voisins qu’elle indique. Elle n’enregistre rien et n’accepte rien ; une proposition n’est jamais un fait.",
    "kind": "Objet de la citation", "source_sha256": "Version du document (sha256)", "quote": "Citation, exactement comme imprimée", "value": "Montant proposé (pour un montant imprimé)", "at": "Position dans le texte du document, si la proposition en donne une (un nombre)",
    "before": "Mots que la proposition place juste avant", "after": "Mots que la proposition place juste après", "go": "Vérifier", "checks": "Vérifications", "check": "Vérification", "res": "Résultat", "outcome": "Issue", "why": "Pourquoi",
    "DOCUMENT_VERSION": "La version du document est dans l’archive, inchangée", "QUOTE_MATCH": "Les mots exacts sont dans le document", "CITED_LOCATION": "Ils sont à l’endroit indiqué", "CONTEXT": "Les mots voisins sont ceux indiqués", "VALUE_IN_QUOTE": "Le montant est imprimé dans la citation",
    "PASS": "oui", "FAIL": "non", "FOUND_ELSEWHERE": "seulement ailleurs", "NOT_PROVIDED": "non indiqué par la proposition", "NOT_RUN": "non vérifié", "NOT_APPLICABLE": "sans objet",
    "READY_FOR_YOUR_REVIEW": "Prête pour votre revue. Cela reste une proposition : le sens des mots, la période et l’unité sont à juger par vous.", "UNCERTAIN": "Incertain : un élément non indiqué par la proposition n’a pas pu être vérifié.", "REFUSED": "Refusée.", "ABSTAINED": "Rien n’a été proposé.",
    "PRINTED_AMOUNT": "un montant imprimé", "EVENT_STATEMENT": "un énoncé sur un événement", "SECTION_HEADING": "un titre de section", "there": "Ce que le document imprime à cet endroit", "n": "Les mêmes mots figurent {n} fois dans ce document.",
    "instr": "Le texte voisin ressemble à une instruction. Il est affiché comme du texte et n’a rien changé.", "ex": "Exemples fictifs (aucun modèle, aucun réseau)", "ex_l": "Réponses fixes sur les documents fictifs d’exercice, pour voir chaque issue.", "by": "Réponse de", "open": "Ouvrir la source archivée à cette citation",
    "nosave": "L’enregistrement d’une proposition vérifiée n’est pas offert : il exigerait sa propre décision d’autorité. Pour utiliser un nombre, citez sa cellule depuis Projets › un document.", "nodoc": "Ouvrez cette page depuis un document, ou collez son sha256.",
    "right": "bonne citation, bon endroit", "wrong_location": "bonne citation, mauvais endroit", "wrong_context": "bonne citation, autres mots voisins", "changed_version": "une autre version du document", "missing_context": "mots voisins non indiqués", "instruction_text": "texte source contenant une instruction",
    "unsupported_type": "un type que cette page ne peut pas vérifier", "claims_acceptance": "une proposition qui se dit acceptée", "provider_error": "le fournisseur échoue",
    "R": {"DOCUMENT_NOT_CITED": "La proposition n’indique pas de version du document. Ajoutez le sha256 du document.", "DOCUMENT_NOT_ARCHIVED": "Cette version du document n’est pas dans cet espace. Demandez la version qui a servi à la proposition.", "DOCUMENT_CHANGED": "Le fichier archivé ne correspond plus à la version citée. Rétablissez le fichier, ou refaites une proposition à partir de la version actuelle.",
          "DOCUMENT_UNREADABLE": "Le fichier archivé est absent ou illisible. Rien n’a été vérifié.", "DOCUMENT_FORMAT": "Les positions d’un PDF ne peuvent pas être vérifiées ici. Passez par Projets › le document pour citer une page.", "QUOTE_MISSING": "La proposition n’a pas de citation.", "QUOTE_NOT_LOCATED": "Ces mots exacts ne sont pas dans ce document.",
          "QUOTE_ELSEWHERE": "Les mots existent dans le document, mais pas à l’endroit indiqué. Les trouver ailleurs n’appuie pas cette proposition.", "CONTEXT_DIFFERS": "Les mots autour de la citation ne sont pas ceux indiqués. Elle peut appartenir à un autre tableau, une autre période ou une autre devise.", "VALUE_NOT_IN_QUOTE": "Le montant proposé n’est pas imprimé dans la citation.",
          "LOCATION_MISSING": "La proposition n’indique pas quel endroit elle vise. Ajoutez la position, ou assez de mots voisins.", "CONTEXT_MISSING": "La proposition n’indique pas les mots voisins. Ajoutez les mots qui précèdent ou qui suivent.", "VALUE_MISSING": "La proposition n’indique aucun montant.",
          "ROUTE_AUTHORITY": "Une proposition ne peut pas se déclarer fait ou approbation. Accepter un fait est une étape de revue distincte.", "ROUTE_UNSUPPORTED": "Ce type d’énoncé ne peut pas être vérifié ici. Choisissez un montant imprimé, un énoncé sur un événement ou un titre de section ; écrivez une prévision ou une opinion comme hypothèse dans une question.",
          "PROPOSAL_SCHEMA": "La proposition contient des champs ou des valeurs que cette page n’accepte pas. Rien n’a été exécuté.", "PROVIDER_ERROR": "Le fournisseur a échoué ; il n’y a rien à vérifier. Le texte de son erreur n’est pas affiché.", "PROVIDER_NO_DOCUMENT": "Aucun document fictif de cet espace ne convient à cet exemple."}}}


def x(k, lang):
    return X["fr" if lang == "fr" else "en"].get(k, k)


def result_html(r: dict, lang: str, q: dict | None = None, root=None) -> str:
    cl = _frtypo.colon(lang); o = []                                 # R03-45 zc: no-break space before the French colon
    o.append(f'<section data-quote-outcome="{e(r["outcome"])}" data-quote-reason="{e(r.get("reason") or "")}"><h2>{e(x("outcome", lang))}</h2><p class="{"banner" if r["outcome"] == "READY_FOR_YOUR_REVIEW" else "flash"}" role="status"><strong>{e(x(r["outcome"], lang))}</strong>'
             + (f' {e(x("R", lang).get(r["reason"], r["reason"]))}' if r.get("reason") else "") + "</p>")
    if r.get("provider"):
        o.append(f'<p class="mut">{e(x("by", lang))}{cl} <code>{e(r["provider"])}</code></p>')
    o.append(K.table(x("checks", lang), [x("check", lang), x("res", lang)], [[e(x(k, lang)), f'<span data-check="{e(k)}" data-check-state="{e(v)}">{e(x(v, lang))}</span>'] for k, v in r["checks"].items()], numeric_from=9))
    if "SOURCE_TEXT_CONTAINS_INSTRUCTION_LIKE_CONTENT" in r["flags"]:
        o.append(f'<p class="flash" data-instruction-flag="1">{e(x("instr", lang))}</p>')
    pr = r.get("printed")
    if pr:
        o.append(f'<p><strong>{e(x("there", lang))}{cl}</strong></p><blockquote data-printed="1">…{e(pr["before"])}<mark>{e(pr["there"])}</mark>{e(pr["after"])}…</blockquote><p class="mut">{e(x("n", lang).format(n=r.get("occurrences", 0)))}</p>')
    p = r.get("proposal") or {}
    if p.get("quote") and r["checks"]["DOCUMENT_VERSION"] == "PASS" and r["checks"]["QUOTE_MATCH"] != "FAIL":
        o.append(f'<p>{SV.open_html(lang, x("open", lang), "", p["quote"], sha=p["source_sha256"])}</p>')          # R03-50 wf (C): no address -> labelled, never a 400 link
    return "".join(o) + "</section>" + claims_html(r, lang, q, root)


def v_check(desk, lang, q) -> bytes:
    g = lambda k: (q.get(k, [""])[0] or "") if isinstance(q, dict) else ""                  # noqa: E731
    ex = g("example"); fictional = R.is_isolated(desk.root); res = None; p = {k: g(k) for k in QC.FIELDS}; p["source_sha256"] = p["source_sha256"] or g("sha")
    if ex in QC.EXAMPLES and fictional:                                         # fixed fictional answers; a real desk never reaches them
        res = QC.from_provider(desk.root, QC.SyntheticProvider(desk.root, ex)); p = {k: str(v) for k, v in (res.get("proposal") or {}).items()}
    elif g("quote") or g("go"):
        res = QC.check(desk.root, p)
    fld = lambda k, n, area=False: (f'<label>{e(x(k, lang))}' + (f'<textarea name="{k}" rows="2" style="width:100%;box-sizing:border-box" maxlength="{n}">{K.esc_exact(p.get(k, ""))}</textarea>' if area else f'<input name="{k}" maxlength="{n}" value="{K.esc_exact(p.get(k, ""))}">') + "</label>")      # noqa: E731
    kinds = "".join(f'<option value="{k}"{" selected" if p.get("kind") == k else ""}>{e(x(k, lang))}</option>' for k in RT.PROPOSAL_KINDS)
    o = [f'<p class="banner">{e(x("lead", lang))}</p>', result_html(res, lang, q, desk.root) if res else (f'<p class="mut">{e(x("nodoc", lang))}</p>' if not p["source_sha256"] else ""),
         f'{K.prg_open("/review/proposal/check", lang)}<div class="grid"><label>{e(x("kind", lang))}<select name="kind">{kinds}</select></label>'
         + fld("source_sha256", 64) + fld("quote", 600, True) + fld("value", 60) + fld("at", 9) + fld("before", 300, True) + fld("after", 300, True) + f'</div><details{" open" if any(p.get(k_) for k_ in CC.CLAIM_FIELDS) else ""}><summary>{e(x("fields", lang))}</summary><div class="grid">' + "".join(fld(k_, n_) for k_, n_ in CC.CLAIM_FIELDS.items()) + f'</div></details><p><button name="go" value="1">{e(x("go", lang))}</button></p></form>', f'<p class="mut" data-no-save="1">{e(x("nosave", lang))}</p>']
    if fictional:
        o.append(f'<section><h2>{e(x("ex", lang))}</h2><p class="mut">{e(x("ex_l", lang))}</p><ul class=c>' + "".join(f'<li><a href="/review/proposal/check?{e(urllib.parse.urlencode({"example": k, "lang": lang}))}">{e(x(k, lang))}</a></li>' for k in QC.EXAMPLES) + "</ul></section>")
    return K.shell(lang, x("title", lang), "thesis", "".join(o), {"sha": p["source_sha256"]} if p.get("source_sha256") else {}, None)


# ---------------------------------------------------------------- R03-45 zc (order §08): what a proposed amount claims, checked against the cited cell
XC = {"en": {
    "c_h": "What the proposal says the amount means", "c_lead": "Each statement of the proposal is compared on its own with what the archived document prints for the cell that holds the number. A statement the document does not make stays an assumption.",
    "c_claim": "Statement", "c_res": "Result",
    "MEASURE": "The quoted row is the named measure", "VALUE": "A cell of that row prints the amount", "SIGN": "Same sign as printed", "PERIOD": "The column is dated with the stated period", "SCALE": "The table states the stated scale",
    "CURRENCY": "The table states the stated currency", "ENTITY": "The stated company name is printed in the document", "CONFLICT": "No other cell prints a different amount for the same line and period",
    "LATER_VERSION": "Later versions of this document (same address)", "BASIS": "Reported, forecast or scheduled, compared with the publication date", "DENOMINATOR": "Per-share or ratio denominator",
    "s_PASS": "yes", "s_FAIL": "no — see why below", "s_NOT_PROVIDED": "not stated by the proposal", "s_NOT_STATED": "not stated by the document: this part is an unverified assumption", "s_NOT_CHECKED": "cannot be checked here",
    "s_AMBIGUOUS": "ambiguous", "s_NONE": "none archived", "s_SAME_IN_LATER": "a later version prints the same amount", "s_DIFFERS_IN_LATER": "a later version prints something else — this may be out of date",
    "NOT_SUPPORTED": "Not supported by the cited document. Nothing was changed; the reasons are listed below.",
    "prop_h": "Proposed amount", "prop": "{v} · scale: {sc} · currency: {cur} · period ending: {per} · measure: {m} · company: {ent}", "ns": "not stated",
    "why_h": "Why it is not supported", "unc_h": "What these checks do not establish",
    "e_PERIOD": "Period: the proposal says the amount is for the period ending {claimed}; the document prints it in the column “{header}” ({printed}).",
    "e_SCALE": "Scale: the proposal reads the number in {claimed}; the table states “{statement}”. In whole units the document’s amount is {document_amount}, the proposal’s {proposal_amount}: a factor of {factor}.",
    "e_CURRENCY": "Currency: the proposal says {claimed}; the document states {printed}.", "e_ENTITY": "Company: “{claimed}” is not printed anywhere in this document.",
    "e_ENTITY_PRINTED": "Company: “{claimed}” is printed in the document. That alone does not show which entity this table reports.",
    "e_SIGN": "Sign: the proposal gives {claimed}; the document prints {printed}.", "e_VALUE": "Amount: no cell of this row prints {claimed}; it prints {printed}.",
    "e_MEASURE": "Measure: the proposal names “{claimed}”, but the quotation is the row “{printed}”.", "e_CONFLICT": "Conflicting values: this document prints {values} for the same line, period and scale. No value is chosen for you.",
    "e_SAME_IN_LATER": "Later versions: {n} later version(s) at the same address print the same amount.", "e_DIFFERS_IN_LATER": "Out of date: a later version at the same address (published {published}) prints {value} for this line. The cited document may be stale.",
    "e_BASIS_FORECAST_AS_FACT": "Forecast presented as fact: the amount is dated {end}, after the document was published ({published}); it cannot be a reported historical amount.",
    "e_BASIS_PAST_AS_FORECAST": "The amount is dated {end}, on or before the document’s publication ({published}); it is not a forecast.",
    "e_DENOMINATOR": "Denominator: the proposal states “per {claimed}”. Denominators are not read from documents here; check it yourself before using a per-unit amount.",
    "e_PERIOD_NOT_STATED": "Period: the document does not date this cell; the proposal’s {claimed} is an unverified assumption.", "e_SCALE_NOT_STATED": "Scale: the document does not state a scale for this cell; the proposal’s scale is an unverified assumption.",
    "e_CURRENCY_NOT_STATED": "Currency: the document does not state a currency for this cell; the proposal’s {claimed} is an unverified assumption.", "e_BASIS_NOT_STATED": "Basis: the document does not date this cell or its publication; “{claimed}” cannot be checked.",
    "e_PERIOD_SEVERAL": "Period: the amount is printed in several dated columns ({dates}); none is chosen for you.", "e_NO_TABLE_ROW": "The quotation is not a table row with numbers, so what the amount means cannot be checked here.",
    "e_SEVERAL_ROWS": "The quotation matches {n} table rows; give the position so that one row is meant.", "e_NO_TABLE_READING": "The document’s tables could not be read, so what the amount means cannot be checked here.",
    "auto": "No automatic update: this page cannot save, apply or adopt the proposed amount. Your calculations use only values you save yourself after a preview.",
    "reject": "Reject this proposal", "rejected": "You rejected this proposal. Nothing was saved: the proposal was never stored, and your research, calculations and history are unchanged.",
    "alt_h": "What the document supports instead", "alt": "{label}: {printed} ({cur}, {sc}) in the column “{header}” ({per}) — table {t}, row {r}, column {c}.",
    "alt_same": "This is the cell for the period you stated.", "alt_other": "The document prints no amount for the period you stated on this line; this is the cell that holds the number, with its own date.",
    "alt_note": "This is what the document prints, not a correction made for you. To use it, cite this cell in a project (Projects › a project › Sources › this document › the cell): saving needs a preview and your confirmation.",
    "alt_stale": "A later version of the document prints something else for this line: check it before you rely on either.", "open_cell": "Open the archived source at this line",
    "alt_cited": "This exact cell is already cited in your projects:", "alt_cited_none": "No saved citation in your projects points to this exact cell yet.", "alt_plans": "funding plans (preview first)", "alt_proj": "project",
    "fields": "What the proposal says the amount means (optional)", "measure": "Measure (row label)", "period_end": "Period end (YYYY-MM-DD)", "scale": "Scale (units, thousands, millions …)", "currency": "Currency (three letters)", "entity": "Company name",
    "basis": "Reported (HISTORICAL), FORECAST or SCHEDULED", "per": "Per (a denominator, for a per-unit amount)", "status": "Status (only PROPOSED is accepted)",
    "unsupported_value": "an amount with the wrong period and scale",
    "R": {"PROPOSED_PRESENTED_AS_CONFIRMED": "A proposal cannot present itself as confirmed, accepted or verified. Nothing was checked or saved.", "CLAIM_FIELD": "A statement of the proposal is not in a form this page accepts. Nothing was acted on.",
          "CLAIM_MEASURE": "The quotation is not the measure the proposal names.", "CLAIM_VALUE": "The amount is not printed on the cited line.", "CLAIM_SIGN": "The amount has the opposite sign of what is printed.",
          "CLAIM_PERIOD": "The document dates this amount differently from the proposal.", "CLAIM_SCALE": "The document states another scale than the proposal.", "CLAIM_CURRENCY": "The document states another currency than the proposal.",
          "CLAIM_ENTITY": "The company the proposal names is not printed in the document.", "CLAIM_CONFLICT": "The document prints different amounts for the same line and period.",
          "CLAIM_LATER_VERSION": "A later version of the document prints something else.", "CLAIM_BASIS": "The proposal presents the amount as something its date does not allow.",
          "CLAIM_PERIOD_OPEN": "The document does not state the period the proposal gives.", "CLAIM_SCALE_OPEN": "The document does not state the scale the proposal gives.", "CLAIM_CURRENCY_OPEN": "The document does not state the currency the proposal gives.",
          "CLAIM_DENOMINATOR_OPEN": "The denominator the proposal gives cannot be checked here.", "CLAIM_BASIS_OPEN": "Whether the amount is reported or forecast cannot be checked here.",
          "CLAIM_MEASURE_OPEN": "Which line the quotation is cannot be established.", "CLAIM_VALUE_OPEN": "The amount cannot be located on one line.", "CLAIM_SIGN_OPEN": "The sign cannot be checked here.",
          "CLAIM_ENTITY_OPEN": "The company cannot be checked here.", "CLAIM_CONFLICT_OPEN": "Conflicting values cannot be checked here.", "CLAIM_LATER_VERSION_OPEN": "Later versions cannot be checked here."}},
 "fr": {
    "c_h": "Ce que la proposition dit du sens du montant", "c_lead": "Chaque énoncé de la proposition est comparé séparément à ce que le document archivé imprime pour la cellule qui contient le nombre. Un énoncé que le document ne fait pas reste une hypothèse.",
    "c_claim": "Énoncé", "c_res": "Résultat",
    "MEASURE": "La ligne citée est la mesure nommée", "VALUE": "Une cellule de cette ligne imprime le montant", "SIGN": "Même signe qu’imprimé", "PERIOD": "La colonne est datée de la période indiquée", "SCALE": "Le tableau indique l’échelle indiquée",
    "CURRENCY": "Le tableau indique la devise indiquée", "ENTITY": "Le nom de société indiqué est imprimé dans le document", "CONFLICT": "Aucune autre cellule n’imprime un montant différent pour la même ligne et la même période",
    "LATER_VERSION": "Versions ultérieures de ce document (même adresse)", "BASIS": "Montant déclaré, prévision ou échéance, comparé à la date de publication", "DENOMINATOR": "Dénominateur par action ou de ratio",
    "s_PASS": "oui", "s_FAIL": "non — voir pourquoi ci-dessous", "s_NOT_PROVIDED": "non indiqué par la proposition", "s_NOT_STATED": "non indiqué par le document : cette partie est une hypothèse non vérifiée", "s_NOT_CHECKED": "impossible à vérifier ici",
    "s_AMBIGUOUS": "ambigu", "s_NONE": "aucune archivée", "s_SAME_IN_LATER": "une version ultérieure imprime le même montant", "s_DIFFERS_IN_LATER": "une version ultérieure imprime autre chose — l’information peut être périmée",
    "NOT_SUPPORTED": "Non appuyée par le document cité. Rien n’a été modifié ; les raisons sont indiquées ci-dessous.",
    "prop_h": "Montant proposé", "prop": "{v} · échelle : {sc} · devise : {cur} · période se terminant le : {per} · mesure : {m} · société : {ent}", "ns": "non indiqué",
    "why_h": "Pourquoi elle n’est pas appuyée", "unc_h": "Ce que ces vérifications n’établissent pas",
    "e_PERIOD": "Période : la proposition dit que le montant porte sur la période se terminant le {claimed} ; le document l’imprime dans la colonne « {header} » ({printed}).",
    "e_SCALE": "Échelle : la proposition lit le nombre en {claimed} ; le tableau indique « {statement} ». En unités, le montant du document est {document_amount}, celui de la proposition {proposal_amount} : un facteur de {factor}.",
    "e_CURRENCY": "Devise : la proposition indique {claimed} ; le document indique {printed}.", "e_ENTITY": "Société : « {claimed} » n’est imprimé nulle part dans ce document.",
    "e_ENTITY_PRINTED": "Société : « {claimed} » est imprimé dans le document. Cela ne montre pas à lui seul quelle entité ce tableau présente.",
    "e_SIGN": "Signe : la proposition donne {claimed} ; le document imprime {printed}.", "e_VALUE": "Montant : aucune cellule de cette ligne n’imprime {claimed} ; elle imprime {printed}.",
    "e_MEASURE": "Mesure : la proposition nomme « {claimed} », mais la citation est la ligne « {printed} ».", "e_CONFLICT": "Valeurs contradictoires : ce document imprime {values} pour la même ligne, la même période et la même échelle. Aucune valeur n’est choisie pour vous.",
    "e_SAME_IN_LATER": "Versions ultérieures : {n} version(s) ultérieure(s) à la même adresse impriment le même montant.", "e_DIFFERS_IN_LATER": "Périmé : une version ultérieure à la même adresse (publiée le {published}) imprime {value} pour cette ligne. Le document cité peut être périmé.",
    "e_BASIS_FORECAST_AS_FACT": "Prévision présentée comme un fait : le montant est daté du {end}, après la publication du document ({published}) ; ce ne peut pas être un montant historique déclaré.",
    "e_BASIS_PAST_AS_FORECAST": "Le montant est daté du {end}, au plus tard à la publication du document ({published}) ; ce n’est pas une prévision.",
    "e_DENOMINATOR": "Dénominateur : la proposition indique « par {claimed} ». Les dénominateurs ne sont pas lus dans les documents ici ; vérifiez-le vous-même avant d’utiliser un montant unitaire.",
    "e_PERIOD_NOT_STATED": "Période : le document ne date pas cette cellule ; le {claimed} de la proposition est une hypothèse non vérifiée.", "e_SCALE_NOT_STATED": "Échelle : le document n’indique pas d’échelle pour cette cellule ; l’échelle de la proposition est une hypothèse non vérifiée.",
    "e_CURRENCY_NOT_STATED": "Devise : le document n’indique pas de devise pour cette cellule ; le {claimed} de la proposition est une hypothèse non vérifiée.", "e_BASIS_NOT_STATED": "Nature : le document ne date pas cette cellule ou sa publication ; « {claimed} » ne peut pas être vérifié.",
    "e_PERIOD_SEVERAL": "Période : le montant est imprimé dans plusieurs colonnes datées ({dates}) ; aucune n’est choisie pour vous.", "e_NO_TABLE_ROW": "La citation n’est pas une ligne de tableau avec des nombres ; le sens du montant ne peut donc pas être vérifié ici.",
    "e_SEVERAL_ROWS": "La citation correspond à {n} lignes de tableau ; indiquez la position pour désigner une seule ligne.", "e_NO_TABLE_READING": "Les tableaux du document n’ont pas pu être lus ; le sens du montant ne peut donc pas être vérifié ici.",
    "auto": "Aucune mise à jour automatique : cette page ne peut ni enregistrer, ni appliquer, ni adopter le montant proposé. Vos calculs n’utilisent que les valeurs que vous enregistrez vous-même après un aperçu.",
    "reject": "Rejeter cette proposition", "rejected": "Vous avez rejeté cette proposition. Rien n’a été enregistré : la proposition n’a jamais été conservée, et vos recherches, vos calculs et votre historique sont inchangés.",
    "alt_h": "Ce que le document appuie à la place", "alt": "{label} : {printed} ({cur}, {sc}) dans la colonne « {header} » ({per}) — tableau {t}, ligne {r}, colonne {c}.",
    "alt_same": "C’est la cellule de la période que vous avez indiquée.", "alt_other": "Le document n’imprime aucun montant pour la période indiquée sur cette ligne ; voici la cellule qui contient le nombre, avec sa propre date.",
    "alt_note": "C’est ce que le document imprime, pas une correction faite pour vous. Pour l’utiliser, citez cette cellule dans un projet (Projets › un projet › Sources › ce document › la cellule) : l’enregistrement demande un aperçu et votre confirmation.",
    "alt_stale": "Une version ultérieure du document imprime autre chose pour cette ligne : vérifiez-la avant de vous fier à l’une ou l’autre.", "open_cell": "Ouvrir la source archivée à cette ligne",
    "alt_cited": "Cette cellule exacte est déjà citée dans vos projets :", "alt_cited_none": "Aucune citation enregistrée dans vos projets ne vise encore cette cellule exacte.", "alt_plans": "plans de financement (aperçu d’abord)", "alt_proj": "projet",
    "fields": "Ce que la proposition dit du sens du montant (facultatif)", "measure": "Mesure (libellé de ligne)", "period_end": "Fin de période (AAAA-MM-JJ)", "scale": "Échelle (unités, milliers, millions…)", "currency": "Devise (trois lettres)", "entity": "Nom de la société",
    "basis": "Déclaré (HISTORICAL), prévision (FORECAST) ou échéance (SCHEDULED)", "per": "Par (un dénominateur, pour un montant unitaire)", "status": "Statut (seul PROPOSED est accepté)",
    "unsupported_value": "un montant avec la mauvaise période et la mauvaise échelle",
    "R": {"PROPOSED_PRESENTED_AS_CONFIRMED": "Une proposition ne peut pas se présenter comme confirmée, acceptée ou vérifiée. Rien n’a été vérifié ni enregistré.", "CLAIM_FIELD": "Un énoncé de la proposition n’a pas une forme acceptée par cette page. Rien n’a été exécuté.",
          "CLAIM_MEASURE": "La citation n’est pas la mesure nommée par la proposition.", "CLAIM_VALUE": "Le montant n’est pas imprimé sur la ligne citée.", "CLAIM_SIGN": "Le montant a le signe opposé à celui imprimé.",
          "CLAIM_PERIOD": "Le document date ce montant autrement que la proposition.", "CLAIM_SCALE": "Le document indique une autre échelle que la proposition.", "CLAIM_CURRENCY": "Le document indique une autre devise que la proposition.",
          "CLAIM_ENTITY": "La société nommée par la proposition n’est pas imprimée dans le document.", "CLAIM_CONFLICT": "Le document imprime des montants différents pour la même ligne et la même période.",
          "CLAIM_LATER_VERSION": "Une version ultérieure du document imprime autre chose.", "CLAIM_BASIS": "La proposition présente le montant comme quelque chose que sa date ne permet pas.",
          "CLAIM_PERIOD_OPEN": "Le document n’indique pas la période donnée par la proposition.", "CLAIM_SCALE_OPEN": "Le document n’indique pas l’échelle donnée par la proposition.", "CLAIM_CURRENCY_OPEN": "Le document n’indique pas la devise donnée par la proposition.",
          "CLAIM_DENOMINATOR_OPEN": "Le dénominateur donné par la proposition ne peut pas être vérifié ici.", "CLAIM_BASIS_OPEN": "Le caractère déclaré ou prévisionnel du montant ne peut pas être vérifié ici.",
          "CLAIM_MEASURE_OPEN": "La ligne visée par la citation ne peut pas être établie.", "CLAIM_VALUE_OPEN": "Le montant ne peut pas être situé sur une seule ligne.", "CLAIM_SIGN_OPEN": "Le signe ne peut pas être vérifié ici.",
          "CLAIM_ENTITY_OPEN": "La société ne peut pas être vérifiée ici.", "CLAIM_CONFLICT_OPEN": "Les valeurs contradictoires ne peuvent pas être vérifiées ici.", "CLAIM_LATER_VERSION_OPEN": "Les versions ultérieures ne peuvent pas être vérifiées ici."}}}
SCALE_TEXT = {"en": {1: "units", 1000: "thousands", 1_000_000: "millions", 1_000_000_000: "billions"}, "fr": {1: "unités", 1000: "milliers", 1_000_000: "millions", 1_000_000_000: "milliards"}}
for _l in ("en", "fr"):                                                         # merged into X so that x() finds them; existing keys are never replaced
    for _k, _v in XC[_l].items():
        if _k == "R":
            for _rk, _rv in _v.items():
                X[_l]["R"].setdefault(_rk, _rv)
        else:
            X[_l].setdefault(_k, _v)


def _num(v, lang) -> str:
    """A whole or decimal amount with grouped thousands (EN 4,000,000; FR 4 000 000 with no-break spaces)."""
    from decimal import Decimal
    d = Decimal(str(v)); s_ = f"{d:,f}" if d != d.to_integral_value() else f"{d.to_integral_value():,}"
    return s_.replace(",", " ").replace(".", ",") if lang == "fr" else s_


def _scale(sc, lang) -> str:
    return SCALE_TEXT["fr" if lang == "fr" else "en"].get(sc, str(sc)) if sc else x("ns", lang)


def _explain(it, lang) -> str:
    k = "e_" + it["code"]; kw = {a: b for a, b in it.items() if a != "code"}
    if it["code"] == "SCALE":
        from decimal import Decimal
        a, b = Decimal(kw["document_amount"]), Decimal(kw["proposal_amount"])
        kw = dict(kw, claimed=_scale(kw["claimed"], lang), document_amount=_num(a, lang), proposal_amount=_num(b, lang), factor=_num(a / b, lang) if b else "—")
    if it["code"] in ("VALUE",):
        kw["printed"] = ", ".join(kw.get("printed") or []) or "—"
    if it["code"] in ("CONFLICT",):
        kw["values"] = ", ".join(kw["values"])
    if it["code"] == "PERIOD_SEVERAL":
        kw["dates"] = ", ".join(kw["dates"])
    if it["code"] == "SAME_IN_LATER":
        kw["n"] = len(kw.get("later") or [])
    if it["code"] == "DIFFERS_IN_LATER":
        dif = next((l_ for l_ in kw.get("later") or [] if l_.get("differs")), {}) or {}
        kw["published"] = dif.get("published") or "—"
        kw["value"] = dif["value"] if dif.get("value") is not None else ("aucun montant (la ligne n’est pas imprimée ou porte plusieurs valeurs)" if lang == "fr" else "no single amount (the line is missing or prints several values)")
    try:
        return x(k, lang).format(**kw)
    except (KeyError, IndexError, ValueError):
        return x(k, lang)


MAX_CITED = 8


def cited_here(root, sha, table, row, col) -> list:
    """Saved citation contexts (current revision) whose locator is exactly this cell: [(context id, revision, project id)]. Read through the
    AI Protection page's own bounded journal reader (no store object, nothing created or locked); unreadable journal -> []."""
    from v9.delta import protection_view as PV
    try:
        st_, allr = PV._store(root)
        if st_ != "OK":
            return []
        out = []
        for r_ in PV._current(allr, "CITATION_CONTEXT"):
            loc = (r_.get("body") or {}).get("locator") or {}
            if (loc.get("doc_sha256"), loc.get("table"), loc.get("row"), loc.get("col")) == (sha, table, row, col):
                out.append((str(r_.get("id")), r_.get("revision"), str((r_.get("body") or {}).get("project") or "")))
        return sorted(out)[:MAX_CITED]
    except Exception:                                                            # noqa: BLE001 -- the list is a convenience; its absence is stated, never a failure
        return []


def _cited_html(root, sha, alt, lang) -> str:
    if root is None or not sha:
        return ""
    hits = cited_here(root, sha, alt["table"], alt["row"], alt["col"])
    if not hits:
        return f'<p class="mut" data-alt-cited="0">{e(x("alt_cited_none", lang))}</p>'
    li = "".join(f'<li data-alt-context="{e(cid)}">{e(cid)} v{e(str(rev))} · <a href="{e(K.href("/project", lang, {"pid": pid}))}">{e(x("alt_proj", lang))} {e(pid)}</a> · '
                 f'<a href="{e(K.href("/project/funding", lang, {"pid": pid}))}">{e(x("alt_plans", lang))}</a></li>' for cid, rev, pid in hits if pid)
    return f'<p data-alt-cited="{len(hits)}">{e(x("alt_cited", lang))}</p><ul class=c>{li}</ul>'


def claims_html(r: dict, lang: str, q: dict | None = None, root=None) -> str:
    """R03-45 zc (§08 steps 2-8): proposed amount, claim checks, the discrepancy explained, no automatic update, reject (writes nothing), and
    what the document supports instead. Read only."""
    import urllib.parse as _u
    from v9.delta import claimcheck as CC
    cc = r.get("claim_check"); p = r.get("proposal") or {}
    if not cc:
        return ""
    cl = _frtypo.colon(lang); ns = x("ns", lang); o = []
    sc = CC.SCALE_WORDS.get(str(p.get("scale") or "").strip().lower()) if p.get("scale") else None
    o.append(f'<section data-claim-proposal="1"><h2>{e(x("prop_h", lang))}</h2><p data-proposed-amount="{e(p.get("value") or "")}">'
             + e(x("prop", lang).format(v=p.get("value") or ns, sc=_scale(sc, lang) if sc else ns, cur=p.get("currency") or ns, per=p.get("period_end") or ns, m=p.get("measure") or ns, ent=p.get("entity") or ns)) + "</p></section>")
    rows = [[e(x(k, lang)), f'<span data-claim="{k}" data-claim-state="{e(v)}">{e(x("s_" + v, lang))}</span>'] for k, v in cc["claims"].items()]
    o.append(f'<section data-claims="1"><h2>{e(x("c_h", lang))}</h2><p class="mut">{e(x("c_lead", lang))}</p>' + K.table(x("c_h", lang), [x("c_claim", lang), x("c_res", lang)], rows, numeric_from=9) + "</section>")
    bad = [it for it in cc["explain"] if it["code"] in ("PERIOD", "SCALE", "CURRENCY", "ENTITY", "SIGN", "VALUE", "MEASURE", "CONFLICT", "DIFFERS_IN_LATER", "BASIS_FORECAST_AS_FACT", "BASIS_PAST_AS_FORECAST")]
    rest = [it for it in cc["explain"] if it not in bad]
    if bad:
        o.append(f'<section data-discrepancies="{len(bad)}"><h2>{e(x("why_h", lang))}</h2><ul class=c>' + "".join(f'<li data-explain="{e(it["code"])}">{e(_explain(it, lang))}</li>' for it in bad) + "</ul></section>")
    if rest:
        o.append(f'<section data-uncertain="{len(rest)}"><h2>{e(x("unc_h", lang))}</h2><ul class=c>' + "".join(f'<li data-explain="{e(it["code"])}">{e(_explain(it, lang))}</li>' for it in rest) + "</ul></section>")
    o.append(f'<p class="banner" data-auto-update="NONE">{e(x("auto", lang))}</p>')
    rejected = bool(q) and (q.get("decision") or [""])[0] == "reject"
    if rejected:
        o.append(f'<p class="flash" role="status" data-rejected="1" data-writes="0">{e(x("rejected", lang))}</p>')
    else:
        hid = "".join(f'<input type="hidden" name="{e(k)}" value="{K.esc_exact(str(v))}">' for k, v in sorted(p.items()) if k in QC.FIELDS) + '<input type="hidden" name="go" value="1">'
        o.append(f'{K.prg_open("/review/proposal/check", lang, data="data-reject-form")}{hid}<button name="decision" value="reject">{e(x("reject", lang))}</button></form>')
    alt = cc.get("alternative")
    if alt:
        o.append(f'<section data-alternative="1" data-alt-table="{alt["table"]}" data-alt-row="{alt["row"]}" data-alt-col="{alt["col"]}" data-alt-value="{e(alt["value"])}" data-alt-period="{e(alt.get("period_end") or "")}" data-alt-scale="{e(str(alt.get("scale") or ""))}">'
                 f'<h2>{e(x("alt_h", lang))}</h2><p>' + e(x("alt", lang).format(label=alt["row_label"], printed=alt["printed"], cur=alt.get("currency") or ns, sc=_scale(alt.get("scale"), lang), header=alt.get("column_header") or ns, per=alt.get("period_end") or ns,
                                                                               t=alt["table"], r=alt["row"], c=alt["col"])) + "</p>"
                 + f'<p class="mut">{e(x("alt_same" if alt.get("same_period_as_claimed") else "alt_other", lang))}</p>'
                 + (f'<p class="flash">{e(x("alt_stale", lang))}</p>' if alt.get("later_version") == "DIFFERS_IN_LATER" else "")
                 + f'<p class="mut" data-alt-needs-confirmation="1">{e(x("alt_note", lang))}</p>'
                 + _cited_html(root, p.get("source_sha256"), alt, lang)
                 + (f'<p>{SV.open_html(lang, x("open_cell", lang), "", (cc.get("document") or {}).get("row_text") or p.get("quote"), sha=p.get("source_sha256"))}</p>' if p.get("source_sha256") else "") + "</section>")
    return "".join(o)

# R03-43 xl: French typography (’ and U+00A0 before ; : ! ?) of this module's French display tables; keys, codes and stored records unchanged
from v9.delta import frtypo as _frtypo  # noqa: E402
_frtypo.fr_tables(X)
