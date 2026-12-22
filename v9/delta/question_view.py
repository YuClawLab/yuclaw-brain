"""The question editor (R03-11 W2): choose evidence, condition and horizon; preview the exact typed condition; save a named
draft. EN/FR, no script, GET re-renders keep every selection and the language; only Save and Rebase post (form token)."""
from __future__ import annotations

import re
import urllib.parse

from v9.delta import authoring as A, desk as K, thesis as T, thesis_view as TV, workspace as w
from v9.delta.contracts import DeltaRefusal

X = {"en": {"title": "Ask a funding question", "lead": "Build a bounded question from evidence already on the desk. Nothing is accepted or approved by saving: it stays a draft.",
            "step1": "1. Company", "company": "Company", "step2": "2. What was known, and when", "cutoff": "Information cutoff", "effect": "Effect of this cutoff", "any": "latest available",
            "elig": "Cases available by this cutoff", "later": "Known but later than this cutoff: never selectable as an input", "hind": "Cites documents later than its own cutoff: cannot start a new draft (see its correction proposal)",
            "step3": "3. Evidence", "case": "Case version", "base": "Inputs taken from", "choose": "choose", "rel_acc": "This case has restricted accounts. Restricted cash pays only its own uses, and releases stay under their contract conditions; this editor cannot change them.",
            "step4": "4. Question", "tpl": "Question type", "FLOOR": "Keep cash at or above a floor through a horizon", "OBLIGATION": "Meet a specific scheduled payment", "PER_SHARE": "Cash per diluted share at a period end (scenario shares)", "from": "From period", "through": "Through period", "op": "Comparison", ">=": "at or above", ">": "strictly above",
            "thr": "Floor amount", "obl": "Scheduled payment", "date": "date", "nodate": "no calendar date in the case", "name": "Short name for this draft", "apply": "Update preview",
            "peek": "A period-end balance test does not prove that a payment due inside the period was met.", "prev": "Preview (not saved)", "stmt": "Exact condition", "ent": "Entity", "ccy": "Currency and unit", "pol": "Financing policy", "pol_v": "no new borrowing, equity, rollover or release beyond the stated inputs", "scope": "Time scope",
            "per_end": "tested at each period end", "cp_y": "period ends, plus a payment-date check using a stated assumption about how annual flows fall within the period", "res": "Result", "src": "From a source", "int": "Interpretation (derived)", "asm": "Scenario assumption", "input": "Input", "value": "Value", "note": "Note", "un": "Still unresolved",
            "paydate": "The payment-date question stays unresolved: this case does not state when the payment falls in the period. The answer above covers the period end only.", "save": "Save as a named draft", "savev": "Save as a new draft revision", "err": "Fix before saving", "ok": "Ready to save. Saving creates a draft only: no fact, policy or workbook is approved.",
            "back": "Back", "revise": "Revising draft", "open": "Open this draft", "ev": "evidence and witness", "cmp": "comparison", "next": "next questions", "rebase": "Rebase", "rb_t": "Rebase preview", "rb_from": "From case", "rb_to": "To case", "rb_fin": "Financial differences between the two cases", "rb_res": "Result before and after", "rb_none": "No later case exists for this draft.", "rb_avail": "A later case is available for this draft",
            "rb_do": "Create a new draft revision bound to this later case", "rb_badv": "This link does not name a saved draft version (a whole number). Open the draft from the question page and choose Rebase there.", "rb_note": "The earlier version stays exactly as it is. Nothing happens unless you confirm this draft revision.", "none": "No thesis exists for this company yet, so there is no evidence to build from.", "missing": "Not computed because inputs are missing"},
     "fr": {"title": "Poser une question de financement", "lead": "Construisez une question bornée à partir des preuves déjà au bureau. Enregistrer n'accepte ni n'approuve rien : cela reste un brouillon.",
            "step1": "1. Société", "company": "Société", "step2": "2. Ce qui était connu, et quand", "cutoff": "Date limite d'information", "effect": "Effet de cette date limite", "any": "dernière disponible",
            "elig": "Dossiers disponibles à cette date limite", "later": "Connu mais postérieur à cette date limite : jamais sélectionnable", "hind": "Cite des documents postérieurs à sa propre date limite : ne peut pas servir de départ (voir sa proposition de correction)",
            "step3": "3. Preuves", "case": "Version du dossier", "base": "Données tirées de", "choose": "choisir", "rel_acc": "Ce dossier a des comptes affectés. La trésorerie affectée ne paie que ses propres usages et les déblocages restent soumis à leurs conditions contractuelles ; cet éditeur ne peut pas les modifier.",
            "step4": "4. Question", "tpl": "Type de question", "FLOOR": "Maintenir la trésorerie au-dessus d'un plancher sur un horizon", "OBLIGATION": "Honorer un paiement prévu précis", "PER_SHARE": "Trésorerie par action diluée en fin de période (actions du scénario)", "from": "Depuis la période", "through": "Jusqu'à la période", "op": "Comparaison", ">=": "au moins à", ">": "strictement au-dessus de",
            "thr": "Montant du plancher", "obl": "Paiement prévu", "date": "date", "nodate": "aucune date calendaire dans le dossier", "name": "Nom court du brouillon", "apply": "Mettre à jour l'aperçu",
            "peek": "Un test du solde de fin de période ne prouve pas qu'un paiement dû pendant la période a été honoré.", "prev": "Aperçu (non enregistré)", "stmt": "Condition exacte", "ent": "Entité", "ccy": "Devise et unité", "pol": "Politique de financement", "pol_v": "aucun nouvel emprunt, capital, refinancement ou déblocage au-delà des données indiquées", "scope": "Portée temporelle",
            "per_end": "testée à chaque fin de période", "cp_y": "fins de période, plus un contrôle à la date de paiement selon une hypothèse déclarée sur la répartition des flux annuels", "res": "Résultat", "src": "Tirée d'une source", "int": "Interprétation (dérivée)", "asm": "Hypothèse de scénario", "input": "Donnée", "value": "Valeur", "note": "Note", "un": "Encore non résolu",
            "paydate": "La question de la date de paiement reste non résolue : ce dossier n'indique pas quand le paiement tombe dans la période. La réponse ci-dessus ne couvre que la fin de période.", "save": "Enregistrer comme brouillon nommé", "savev": "Enregistrer comme nouvelle révision", "err": "À corriger avant d'enregistrer", "ok": "Prêt à enregistrer. Enregistrer crée seulement un brouillon : aucun fait, aucune politique, aucun classeur n'est approuvé.",
            "back": "Retour", "revise": "Révision du brouillon", "open": "Ouvrir ce brouillon", "ev": "preuves et contre-exemple", "cmp": "comparaison", "next": "questions suivantes", "rebase": "Rebaser", "rb_t": "Aperçu du rebasage", "rb_from": "Depuis le dossier", "rb_to": "Vers le dossier", "rb_fin": "Différences financières entre les deux dossiers", "rb_res": "Résultat avant et après", "rb_none": "Aucun dossier postérieur n'existe pour ce brouillon.", "rb_avail": "Un dossier postérieur est disponible pour ce brouillon",
            "rb_do": "Créer une nouvelle révision du brouillon liée à ce dossier", "rb_badv": "Ce lien ne désigne pas une version enregistrée du brouillon (un nombre entier). Ouvrez le brouillon depuis la page de la question et choisissez Rebaser.", "rb_note": "La version antérieure reste telle quelle. Rien ne se passe sans la confirmation de cette révision du brouillon.", "none": "Aucune thèse n'existe encore pour cette société ; il n'y a donc pas de preuves à utiliser.", "missing": "Non calculé : données manquantes"}}
FIELDS = ("company", "cutoff", "case", "base", "tpl", "obl", "from", "through", "op", "thr", "name", "tid", "v", "back", "calc_legacy", "calc_exact", "calc_dated", "pid") + A.RC_FIELDS     # R03-28 W03: dated receipts
RX = {"en": {"h": "Dated receipts for the payment-date check (optional)", "lead": "Each receipt has an amount in the case's unit, a date (or 'date unknown'), whether it was received, is assumed, is only planned or is capacity, and where its amount comes from. "
             "Only received or assumed receipts with a known date are cash in this check; a later receipt never makes the payment on time.", "on": "Use the dated engine even with no receipt",
             "label": "Label", "amount": "Amount", "when": "Date known?", "DATE": "date known", "UNKNOWN": "date unknown", "date": "Date (YYYY-MM-DD)", "occ": "Occurrence", "origin": "Amount from", "ref": "Source context (CC-n@revision, for 'source') or period bridge (BR-n@revision, for 'derived')", "note": "Note (what is assumed)",
             "RECEIVED": "received (completed)", "ASSUMED": "assumed to occur", "PLANNED": "planned (not cash)", "CAPACITY": "capacity or facility (not a receipt)", "CUSTOMER_INPUT": "customer input", "ASSUMPTION": "assumption", "SOURCE": "source (cited context)", "DERIVED": "derived (a saved period bridge; amount computed, use assumed)",
             "dv_tok": "Derived inputs checked in this preview", "dv_lead": "A derived amount comes from its saved period bridge: both source cells are re-read now and the subtraction is recomputed. Saving needs this preview; if a cell or the bridge changes first, saving is refused.",
             "row": "Receipt", "o_h": "Same-day order on the payment date (optional)", "o_lead": "Leave 'not stated' unless a source says, or you explicitly assume, how receipts and the payment settle within that day. Not stated: both orders are tested and a difference is shown, never resolved in your favour.",
             "o_order": "Named order", "UNKNOWN": "not stated (both tested)", "RECEIPTS_FIRST": "receipts before the payment", "PAYMENTS_FIRST": "the payment before receipts", "o_basis": "Basis", "o_ref": "Source context (CC-n@revision)", "o_note": "Note (what is assumed or quoted)",
             "o_edge": "Stated edge", "o_first": "First", "o_then": "then", "o_none": "—",
             "rev_h": "Change against the saved version", "rev_v": "Saved version v{v}", "rev_now": "This preview", "rev_note": "The saved version stays exactly as it is; saving creates a new draft revision."},
      "fr": {"h": "Encaissements datés pour le contrôle à la date de paiement (facultatif)", "lead": "Chaque encaissement a un montant dans l'unité du dossier, une date (ou « date inconnue »), s'il est reçu, supposé, seulement prévu ou une capacité, et l'origine de son montant. "
             "Seuls les encaissements reçus ou supposés à date connue comptent comme trésorerie dans ce contrôle ; un encaissement postérieur ne rend jamais le paiement ponctuel.", "on": "Utiliser le moteur daté même sans encaissement",
             "label": "Libellé", "amount": "Montant", "when": "Date connue ?", "DATE": "date connue", "UNKNOWN": "date inconnue", "date": "Date (AAAA-MM-JJ)", "occ": "Réalisation", "origin": "Montant tiré de", "ref": "Contexte source (CC-n@révision, pour « source ») ou pont entre périodes (BR-n@révision, pour « dérivé »)", "note": "Note (ce qui est supposé)",
             "RECEIVED": "reçu (réalisé)", "ASSUMED": "supposé se réaliser", "PLANNED": "prévu (pas de trésorerie)", "CAPACITY": "capacité ou facilité (pas un encaissement)", "CUSTOMER_INPUT": "saisie du client", "ASSUMPTION": "hypothèse", "SOURCE": "source", "DERIVED": "dérivé (un pont entre périodes enregistré ; montant calculé, usage supposé)",
             "dv_tok": "Données dérivées vérifiées dans cet aperçu", "dv_lead": "Un montant dérivé vient de son pont entre périodes enregistré : les deux cellules sources sont relues maintenant et la soustraction est recalculée. L'enregistrement exige cet aperçu ; si une cellule ou le pont change avant, l'enregistrement est refusé.",
             "row": "Encaissement", "o_h": "Ordre du jour à la date de paiement (facultatif)", "o_lead": "Laissez « non indiqué » sauf si une source indique, ou si vous supposez explicitement, comment les encaissements et le paiement se règlent dans la journée. Non indiqué : les deux ordres sont testés et l'écart est montré, jamais tranché en votre faveur.",
             "o_order": "Ordre nommé", "UNKNOWN": "non indiqué (les deux testés)", "RECEIPTS_FIRST": "encaissements avant le paiement", "PAYMENTS_FIRST": "le paiement avant les encaissements", "o_basis": "Base", "o_ref": "Contexte source (CC-n@révision)", "o_note": "Note (ce qui est supposé ou cité)",
             "o_edge": "Ordre indiqué", "o_first": "D'abord", "o_then": "puis", "o_none": "—",
             "rev_h": "Changement par rapport à la version enregistrée", "rev_v": "Version enregistrée v{v}", "rev_now": "Cet aperçu", "rev_note": "La version enregistrée reste telle quelle ; enregistrer crée une nouvelle révision du brouillon."}}


def rx(k, lang):
    return RX["fr" if lang == "fr" else "en"].get(k, k)


def _receipt_fields(f, lang) -> str:
    """R03-28 W03: the dated-receipt rows of a payment-date question (plain fields, keyboard-reachable, kept on every GET re-render)."""
    e = K.esc; o = [f'<fieldset data-dated-receipts="1"><legend>{e(rx("h", lang))}</legend><p class="mut">{e(rx("lead", lang))}</p>',
                    f'<p><label><input type="checkbox" name="rc_on" value="1"{" checked" if f.get("rc_on") == "1" else ""}> {e(rx("on", lang))}</label></p>']
    sel = lambda name, opts, cur: f'<select id="f-{e(name)}" name="{e(name)}">' + "".join(f'<option value="{K.esc_exact(v)}"{" selected" if v == cur else ""}>{e(rx(v, lang))}</option>' for v in opts) + "</select>"
    for i in range(1, A.RC_ROWS + 1):
        g = lambda k: f.get(f"rc_{i}_{k}", "")
        o.append(f'<fieldset><legend>{e(rx("row", lang))} R{i}</legend>'
                 f'<label for="f-rc_{i}_label">{e(rx("label", lang))}</label> <input id="f-rc_{i}_label" name="rc_{i}_label" value="{K.esc_exact(g("label"))}" maxlength="80" size="18"> '
                 f'<label for="f-rc_{i}_amount">{e(rx("amount", lang))}</label> <input id="f-rc_{i}_amount" name="rc_{i}_amount" value="{K.esc_exact(g("amount"))}" inputmode="decimal" size="8"> '
                 f'<label for="f-rc_{i}_when">{e(rx("when", lang))}</label> {sel(f"rc_{i}_when", ("DATE", "UNKNOWN"), g("when") or "DATE")} '
                 f'<label for="f-rc_{i}_date">{e(rx("date", lang))}</label> <input id="f-rc_{i}_date" name="rc_{i}_date" value="{K.esc_exact(g("date"))}" size="10" maxlength="10"> '
                 f'<label for="f-rc_{i}_occ">{e(rx("occ", lang))}</label> {sel(f"rc_{i}_occ", T.RECEIPT_OCCURRENCES, g("occ") or "ASSUMED")} '
                 f'<label for="f-rc_{i}_origin">{e(rx("origin", lang))}</label> {sel(f"rc_{i}_origin", T.RECEIPT_ORIGINS, g("origin") or "ASSUMPTION")} '
                 f'<label for="f-rc_{i}_ref">{e(rx("ref", lang))}</label> <input id="f-rc_{i}_ref" name="rc_{i}_ref" value="{K.esc_exact(g("ref"))}" size="10" maxlength="16"> '
                 f'<label for="f-rc_{i}_note">{e(rx("note", lang))}</label> <input id="f-rc_{i}_note" name="rc_{i}_note" value="{K.esc_exact(g("note"))}" maxlength="200" size="24"></fieldset>')
    o.append(_order_fields(f, lang, sel))
    o.append("</fieldset>")
    return "".join(o)


def _order_fields(f, lang, sel) -> str:
    """R03-29 W01: the named same-day order and up to three [first, then] edges over PAY and R1-R4, each with its basis."""
    e = K.esc; g = lambda k: f.get(k, "")
    ev = ("", "PAY", "R1", "R2", "R3", "R4")
    evsel = lambda name, cur: f'<select id="f-{e(name)}" name="{e(name)}">' + "".join(f'<option value="{K.esc_exact(v)}"{" selected" if v == cur else ""}>{e(v or rx("o_none", lang))}</option>' for v in ev) + "</select>"
    o = [f'<fieldset data-same-day-order="1"><legend>{e(rx("o_h", lang))}</legend><p class="mut">{e(rx("o_lead", lang))}</p>',
         f'<label for="f-sd_order">{e(rx("o_order", lang))}</label> {sel("sd_order", ("UNKNOWN", "RECEIPTS_FIRST", "PAYMENTS_FIRST"), g("sd_order") or "UNKNOWN")} '
         f'<label for="f-sd_basis">{e(rx("o_basis", lang))}</label> {sel("sd_basis", ("ASSUMPTION", "SOURCE"), g("sd_basis") or "ASSUMPTION")} '
         f'<label for="f-sd_ref">{e(rx("o_ref", lang))}</label> <input id="f-sd_ref" name="sd_ref" value="{K.esc_exact(g("sd_ref"))}" size="10" maxlength="16"> '
         f'<label for="f-sd_note">{e(rx("o_note", lang))}</label> <input id="f-sd_note" name="sd_note" value="{K.esc_exact(g("sd_note"))}" maxlength="200" size="24">']
    for i in range(1, A.ED_ROWS + 1):
        o.append(f'<fieldset><legend>{e(rx("o_edge", lang))} {i}</legend><label for="f-ed_{i}_earlier">{e(rx("o_first", lang))}</label> {evsel(f"ed_{i}_earlier", g(f"ed_{i}_earlier"))} '
                 f'<label for="f-ed_{i}_later">{e(rx("o_then", lang))}</label> {evsel(f"ed_{i}_later", g(f"ed_{i}_later"))} '
                 f'<label for="f-ed_{i}_basis">{e(rx("o_basis", lang))}</label> {sel(f"ed_{i}_basis", ("ASSUMPTION", "SOURCE"), g(f"ed_{i}_basis") or "ASSUMPTION")} '
                 f'<label for="f-ed_{i}_ref">{e(rx("o_ref", lang))}</label> <input id="f-ed_{i}_ref" name="ed_{i}_ref" value="{K.esc_exact(g(f"ed_{i}_ref"))}" size="10" maxlength="16"> '
                 f'<label for="f-ed_{i}_note">{e(rx("o_note", lang))}</label> <input id="f-ed_{i}_note" name="ed_{i}_note" value="{K.esc_exact(g(f"ed_{i}_note"))}" maxlength="200" size="24"></fieldset>')
    o.append("</fieldset>")
    return "".join(o)


def x(k, lang):
    return X["fr" if lang == "fr" else "en"][k]


def _q(q, k):
    return (q.get(k, [""])[0] or "").strip()


def safe_back(v) -> str:
    return v if v.startswith("/") and not v.startswith("//") and "\\" not in v else ""


def back_href(back, lang) -> str:
    """R03-45 zg (ZG-D03): a return address without a language opens the English page; it keeps the page's language."""
    return back if not back or "lang=" in back else back + ("&" if "?" in back else "?") + "lang=" + ("fr" if lang == "fr" else "en")


def _select(name, label, options, value, lang, blank=True) -> str:
    e = K.esc
    opts = (f'<option value="">{e(x("choose", lang))}</option>' if blank else "") + "".join(f'<option value="{K.esc_exact(v)}"{" selected" if str(v) == str(value) else ""}>{e(l)}</option>' for v, l in options)
    return f'<p><label for="f-{e(name)}">{e(label)}</label><br><select id="f-{e(name)}" name="{e(name)}">{opts}</select></p>'


def _prefill(desk, q, lang=None):
    """Reopening a saved draft restores its exact inputs, source version and cutoff. R03-52 xj (R0352-XJ-FRPOINT-01): on a French page the
    stored floor (canonical '0.5') is written the French way ('0,5'), so the French field follows the French rule only."""
    tid, v = _q(q, "tid"), _q(q, "v")
    if not tid or _q(q, "tpl"):
        return q
    st = TV.store_for(desk); r = st.get(tid, int(v) if v.isdecimal() else None); s = r["spec"]; au = s.get("authoring") or {}; ob = au.get("obligation") or {}
    out = dict(q); fill = {"company": s["entity"], "cutoff": au.get("cutoff") or "", "case": s["case"]["digest"], "base": f'{au.get("base", {}).get("thesis_id")}.v{au.get("base", {}).get("version")}', "tpl": au.get("template", "FLOOR"),
                           "obl": f'{ob.get("key")}|{ob.get("period")}' if ob else "", "from": s["from"], "through": s["through"], "op": s["operator"], "thr": s["threshold"], "name": (s.get("question") or {}).get("en", ""), "v": str(r["version"]),
                           "calc_legacy": "1" if s.get("schema") == T.SPEC_SCHEMA else "",           # R03-32: a recorded spec/1 question stays legacy unless the box is ticked
                           "calc_dated": "1" if s.get("schema") == T.SPEC_SCHEMA_EXACT else ""}      # R03-33: a recorded spec/2 (dated-only exact) question likewise
    cp0 = (s.get("checkpoints") or [{}])[0]
    if "receipts" in cp0:                                                       # R03-28 W03 d: reopening keeps dates, labels, notes, states and units
        fill["rc_on"] = "1"
        for i, r_ in enumerate(cp0["receipts"][:A.RC_ROWS], 1):
            # R03-30: a derived amount comes from its bridge (blank on reopen)
            fill.update({f"rc_{i}_label": r_.get("label") or "", f"rc_{i}_amount": "" if r_.get("origin") == "DERIVED" else (r_.get("amount") or ""), f"rc_{i}_when": "UNKNOWN" if r_.get("date_status") == "UNKNOWN" else "DATE", f"rc_{i}_date": r_.get("date") or "",
                         f"rc_{i}_occ": r_.get("occurrence") or "", f"rc_{i}_origin": r_.get("origin") or "", f"rc_{i}_ref": r_.get("ref") or "", f"rc_{i}_note": r_.get("note") or ""})
        od = cp0.get("ordering") or {}                                           # R03-29 W01: the stated order and edges with their provenance
        if od:
            fill.update({"sd_order": od.get("same_day") or "UNKNOWN", "sd_basis": od.get("basis") or "ASSUMPTION", "sd_ref": od.get("ref") or "", "sd_note": od.get("note") or ""})
            for i, ed in enumerate((od.get("edges") or [])[:A.ED_ROWS], 1):
                fill.update({f"ed_{i}_later": ed.get("later") or "", f"ed_{i}_earlier": ed.get("earlier") or "", f"ed_{i}_basis": ed.get("basis") or "ASSUMPTION", f"ed_{i}_ref": ed.get("ref") or "", f"ed_{i}_note": ed.get("note") or ""})
    if lang == "fr" and re.fullmatch(r"-?\d+(?:\.\d+)?", str(fill.get("thr") or "")):
        fill["thr"] = str(fill["thr"]).replace(".", ",")
    for k, val in fill.items():
        out[k] = [val]
    import re as _re
    for i in range(1, A.RC_ROWS + 1):                                           # R03-30 W03 b: carry a revised derived input into a new version (identifiers only)
        nv = _q(q, f"dvnew_{i}")
        if nv and _re.fullmatch(r"BR-[0-9]{1,6}@[0-9]{1,6}", nv) and (out.get(f"rc_{i}_origin") or [""])[0] == "DERIVED":
            out[f"rc_{i}_ref"] = [nv]; out[f"rc_{i}_amount"] = [""]
    return out


CALC = {"legacy": {"en": "This question was saved under the legacy precision (thesis spec/1): its annual period engine and its payment-date check write amounts to 6 decimals of the case unit (one dollar in USD millions). Its saved versions stay as recorded.",
                   "fr": "Cette question a été enregistrée avec la précision historique (thesis spec/1) : son calcul annuel par période et son contrôle à la date de paiement écrivent les montants à 6 décimales de l’unité du dossier (un dollar en millions de USD). Ses versions enregistrées restent telles quelles."},
        "dated": {"en": "This question was saved under the dated-only exact contract (thesis spec/2): its payment-date check is exact, but the annual period engine that feeds it, and every period margin, use 6 decimals of the case unit (one dollar in USD millions). Its saved versions stay as recorded.",
                  "fr": "Cette question a été enregistrée selon le contrat exact limité au contrôle daté (thesis spec/2) : son contrôle à la date de paiement est exact, mais le calcul annuel par période qui l’alimente, et chaque marge de période, utilisent 6 décimales de l’unité du dossier (un dollar en millions de USD). Ses versions enregistrées restent telles quelles."},
        "opt": {"en": "Save the new version under the full exact calculation contract (spec/3) — opt-in; the comparison with the saved version is shown before saving. Recorded allocation fractions are kept as recorded.",
                "fr": "Enregistrer la nouvelle version selon le contrat de calcul exact complet (spec/3) — sur option ; la comparaison avec la version enregistrée est affichée avant l’enregistrement. Les fractions de répartition enregistrées sont conservées telles quelles."},
        "exact": {"en": "Calculation: full exact (thesis spec/3): the annual period engine, every margin and the payment-date check calculate and record amounts without rounding; a value with no terminating decimal is kept as an exact fraction.",
                  "fr": "Calcul : exact complet (thesis spec/3) : le calcul annuel par période, chaque marge et le contrôle à la date de paiement calculent et enregistrent les montants sans arrondi ; une valeur sans décimale finie est conservée comme fraction exacte."}}


def v_question_preview(desk, lang, pv, rec, csrf=None) -> bytes:
    """R03-52 xj (R0352-XJ-QPRG-01): GET /question?pv=<id>: the builder and preview of a stored preview (qpreview). In the language it was
    typed in, the floor is shown as typed; in the other language it is shown that language's way (0,5 <-> 0.5: the same value, never
    rescaled). A preview already saved says so and links to the saved draft; confirming it again opens that same draft."""
    from v9.delta import qpreview as QP
    e = K.esc; L = "fr" if lang == "fr" else "en"
    if rec["state"] == QP.SAVED:
        loc = rec.get("location") or ""; W = QP.SAVED_NOTE[L]
        body = (f'<section role="status" data-preview-state="SAVED" aria-labelledby="h-pvs"><h2 id="h-pvs">{e(W["s"])}</h2><p>{e(W["again"])}</p>'
                f'<p><a href="{e(loc + ("&" if "?" in loc else "?") + urllib.parse.urlencode({"lang": L}))}">{e(W["open"])}</a></p></section>')
        q_ = {k: rec[k] for k in ("company", "pid") if rec.get(k)}
        body += f'<p><a href="{e(K.href("/question", L, q_))}">{e(x("title", L))}</a></p>'
        return K.shell(L, x("title", L), "thesis", body, {"pv": pv}, rec.get("company") or None)
    f = {k: list(v) for k, v in rec["fields"].items()}
    if rec.get("lang") != L and f.get("thr") and f["thr"][0].strip():
        canon = thr_by_language(f["thr"][0], rec.get("lang"))
        if re.fullmatch(r"-?\d+(?:\.\d+)?", canon):
            f["thr"] = [canon.replace(".", ",") if L == "fr" else canon]
    return v_question(desk, L, f, csrf=csrf, pv=pv)


def v_question(desk, lang, q, csrf=None, pv=None) -> bytes:
    e = K.esc; q = _prefill(desk, q, lang); tkr = _q(q, "company").upper(); back = safe_back(_q(q, "back")); o = [f'<p class="banner">{e(x("lead", lang))}</p>']
    if not TV.theses_for(desk, tkr) if tkr else True:
        return _pick_company(desk, lang, tkr, _q(q, "pid"))
    f = {k: _q(q, k) for k in FIELDS}
    if f["tid"]:
        o.append(f'<p class="flash" role="status">{e(x("revise", lang))} {e(f["tid"])}</p>')
    cuts = A.cutoffs_for(desk, tkr); el = A.eligibility(desk, tkr, f["cutoff"] or None)
    # R03-51 xp (XP-QBUILD-POST-01, W-J-03): the builder submits by POST (read only: the same page is rendered, nothing is saved), so a typed
    # threshold, receipt amounts, labels, notes, dates and source references never enter the address bar or the browser history. Links INTO
    # the builder carry only ids and still open by GET.
    o.append(f'<form method="post" action="/question?lang={K.esc_exact(lang)}">' + (f'<input type="hidden" name="csrf" value="{K.esc_exact(csrf)}">' if csrf else "")
             + f'<input type="hidden" name="company" value="{K.esc_exact(tkr)}"><input type="hidden" name="back" value="{K.esc_exact(back)}">' + (f'<input type="hidden" name="pid" value="{K.esc_exact(f["pid"])}">' if f["pid"] else ""))     # R03-43 xd: the project this question is asked from
    if f["tid"]:
        o.append(f'<input type="hidden" name="tid" value="{K.esc_exact(f["tid"])}"><input type="hidden" name="v" value="{K.esc_exact(f["v"])}">')
    o.append(f'<fieldset><legend>{e(x("step2", lang))}</legend>' + _select("cutoff", x("cutoff", lang), [("", x("any", lang))] + [(c, c) for c in cuts], f["cutoff"], lang, blank=False))
    lab_case = lambda r_: f'{r_["version"]} · {r_["cutoff"][:19]} · {", ".join(sorted({t_["tid"] for t_ in r_["theses"]}))} · {r_["digest"][:8]}'
    o.append(f'<p><strong>{e(x("effect", lang))}</strong></p><ul><li>{e(x("elig", lang))}{_frtypo.colon(lang)} {e(", ".join(lab_case(r_) for r_ in el["eligible"]) or "—")}</li>')
    if el["later"]:
        o.append(f'<li class="chg">{e(x("later", lang))}{_frtypo.colon(lang)} {e(", ".join(lab_case(r_) for r_ in el["later"]))}</li>')
    if el["hindsight"]:
        o.append(f'<li class="chg">{e(x("hind", lang))}{_frtypo.colon(lang)} {e(", ".join(lab_case(r_) for r_ in el["hindsight"]))}</li>')
    o.append("</ul></fieldset>")
    case_opts = [(r_["digest"], lab_case(r_)) for r_ in el["eligible"]]
    if not f["case"] and len(case_opts) == 1:
        f["case"] = case_opts[0][0]
    o.append(f'<fieldset><legend>{e(x("step3", lang))}</legend>' + _select("case", x("case", lang), case_opts, f["case"], lang))
    row = next((r_ for r_ in el["eligible"] if r_["digest"] == f["case"]), None)
    case = TV.store_for(desk).case(f["case"]) if row else None
    if row:
        latest = {}
        for t_ in row["theses"]:
            latest[t_["tid"]] = t_
        base_opts = [(f'{t_["tid"]}.v{t_["version"]}', f'{t_["tid"]} v{t_["version"]}') for t_ in latest.values()]
        if not f["base"] and base_opts:
            f["base"] = base_opts[0][0]
        o.append(_select("base", x("base", lang), base_opts, f["base"], lang))
        if case and A.restricted_accounts(case):
            o.append(f'<p class="flash" role="status">{e(x("rel_acc", lang))}</p>')
    o.append("</fieldset>")
    o.append(f'<fieldset><legend>{e(x("step4", lang))}</legend>' + _select("tpl", x("tpl", lang), [(t_, x(t_, lang)) for t_ in A.TEMPLATES], f["tpl"], lang))
    periods = A.singles(case) if case else []
    if f["tpl"] == "OBLIGATION" and case:
        base_rec = _base_spec(desk, f["base"]); obs = A.obligations(case, base_rec["base"]) if base_rec else A.obligations(case); lab_ob = lambda r_: f'{K.L(r_["label"], lang) if isinstance(r_["label"], dict) else r_["label"]} — {r_["period"]}: {r_["amount"]} — ' + (f'{x("date", lang)} {r_["date"]}' if r_.get("date") else x("nodate", lang))
        o.append(_select("obl", x("obl", lang), [(f'{r_["key"]}|{r_["period"]}', lab_ob(r_)) for r_ in obs], f["obl"], lang))
        o.append(_receipt_fields(f, lang))
    else:                                                                       # R03-30 W02 a: receipt fields that arrived by a link survive the case/template steps
        o.append("".join(f'<input type="hidden" name="{e(k)}" value="{K.esc_exact(f[k])}">' for k in A.RC_FIELDS if k != "dv_tok" and f.get(k)))
    if case and f["tpl"] != "OBLIGATION":
        o.append(_select("from", x("from", lang), [(p_, p_) for p_ in periods], f["from"], lang) + _select("through", x("through", lang), [(p_, p_) for p_ in periods], f["through"], lang))
    o.append(_select("op", x("op", lang), [(">=", x(">=", lang)), (">", x(">", lang))], f["op"] or ">=", lang, blank=False))
    o.append(f'<p><label for="f-thr">{e(x("thr", lang))}</label><br><input id="f-thr" name="thr" value="{K.esc_exact(f["thr"])}" inputmode="decimal" size="14"></p>')
    if f.get("calc_legacy") or f.get("calc_dated"):                              # R03-32/R03-33 W01: explicit, visible opt-in to the full exact contract for a new version
        kind = "legacy" if f.get("calc_legacy") else "dated"
        o.append(f'<input type="hidden" name="calc_{kind}" value="1"><p class="mut" data-precision="{w.PRECISION_LEGACY if kind == "legacy" else "DATED_ONLY_EXACT"}" data-contract="{"LEGACY" if kind == "legacy" else "DATED_ONLY_EXACT"}">{e(CALC[kind][lang if lang == "fr" else "en"])}</p>'
                 f'<p><label><input type="checkbox" name="calc_exact" value="1"{" checked" if f.get("calc_exact") else ""}> {e(CALC["opt"][lang if lang == "fr" else "en"])}</label></p>')
    else:
        o.append(f'<p class="mut" data-precision="{w.PRECISION_FULL}" data-contract="FULL_EXACT">{e(CALC["exact"][lang if lang == "fr" else "en"])}</p>')
    o.append(f'<p class="mut">{e(x("peek", lang))}</p></fieldset>')    # R03-48 wj (R0348-WJ-QNAME-01): the typed short name is asked in the save form only (R03-51 xp: this form is POST too)
    o.append(f'<p><button>{e(x("apply", lang))}</button></p></form>')
    if f["tpl"]:
        f["op"] = f["op"] or ">="
        o.append(_preview(desk, lang, tkr, dict(f, thr=thr_by_language(f["thr"], lang)), csrf, pv))   # R03-51 xj (R0351-XJ-THR-01): the typed field keeps what was typed
    if f["tid"] and f["case"]:
        o.append(_rebase_links(desk, lang, tkr, f))
    if back:
        o.append(f'<p><a href="{e(back_href(back, lang))}">{e(x("back", lang))}</a></p>')
    return K.shell(lang, f'{x("title", lang)} — {tkr}', "thesis", "".join(o), {"pv": pv} if pv else {k: f[k] for k in FIELDS if f[k]}, tkr)   # R03-52 xj: a stored preview's links carry its id only


def _pick_company(desk, lang, tkr, pid="") -> bytes:
    from v9.delta import canada_view as CV
    e = K.esc; st = TV.store_for(desk); ents = sorted({st.get(i)["spec"]["entity"] for i in st.ids()})
    body = f'<p class="banner">{e(x("lead", lang))}</p>' + (f'<p class="flash" role="status">{e(x("none", lang))}</p>' if tkr else "") + f'<h2>{e(x("step1", lang))}</h2><ul>' + "".join(f'<li><a href="{e(K.href("/question", lang, {"company": t_, **({"pid": pid, "back": "/project?pid=" + pid} if pid else {})}))}">{e(t_)}</a></li>' for t_ in ents) + "</ul>"
    if pid:                                                                       # R03-45 zg (ZG-D03): opened from a project, the list had no way back
        body += f'<p><a href="{e(K.href("/project", lang, {"pid": pid}))}">{e(x("back", lang))}</a></p>'
    return K.shell(lang, x("title", lang), "desk", body, {}, None)


def _base_spec(desk, ref):
    import re
    m = re.fullmatch(r"(.+)\.v(\d+)", ref or "")
    try:
        return TV.store_for(desk).get(m.group(1), int(m.group(2)))["spec"] if m else None
    except DeltaRefusal:
        return None


# R03-44 yj (R0343-XL-ENGINE-FR, YJ-REBASE-FR-01): a form problem is generated at this request (authoring.problem / check); the French page sets
# its template words in French typography (fr_generated: values typed in the form keep their bytes). An engine validation reason (check(): the
# same English 'CODE: detail' in both fields) is shown in French by its code. The rebase preview showed its problems and statement in English.
RB_STATEMENT_EN = "the draft keeps its own inputs and condition; only the bound case changes. Earlier versions stay as they were."
RB_STATEMENT_FR = "Le brouillon garde ses propres données et sa condition\u00a0; seul le dossier lié change. Les versions antérieures restent telles quelles."


def problem_text(p_, lang) -> str:
    if lang != "fr":
        return p_["en"]
    fr_, en_ = p_.get("fr") or p_["en"], p_["en"]
    if fr_ == en_ and re.match(r"^[A-Z][A-Z0-9_]+: ", en_ or ""):
        return K.reason_text(en_, lang)
    return _frtypo.fr_generated(fr_, en_)


POINT_FR = "not a number (French page, point): "      # R03-52 xj: a point typed on the French page -> the editor's French 'use a comma' message


def thr_by_language(raw, lang) -> str:
    """R03-51 xj (R0351-XJ-THR-01): the floor typed in the question editor, read by the page language's rule (fplan.parse_amount: fr comma
    decimal and space grouping, en point decimal and comma grouping in threes) and handed on as a plain decimal. Before, the comma was always
    dropped as a thousands separator: '0,5' typed on the French page became a question about 5. Kept unchanged: an empty field (the editor
    reports it), an exact rational 'p/q' and a plain decimal such as '0.5' (what a reopened draft carries). Anything else that is not a number
    under the page's rule is handed on as a value no reader accepts, so the editor refuses it by name; it is never rescaled."""
    t = (raw or "").strip()
    # R03-52 xj (R0352-XJ-FRPOINT-01): on the French page a plain point decimal is no longer let through ('1.234' was read as 1.234 where a
    # point groups thousands); the French field follows the funding editor's French rule exactly, and a reopened draft arrives as '0,5'.
    if not t or re.fullmatch(r"-?\d+/\d+", t) or (lang != "fr" and re.fullmatch(r"-?\d+(?:\.\d+)?", t)):
        return t
    from v9.delta import fplan as _F
    try:
        return _F.parse_amount(t, "fr" if lang == "fr" else "en")
    except DeltaRefusal:
        return (POINT_FR if lang == "fr" and "." in t else "not a number: ") + t


def _preview(desk, lang, tkr, f, csrf, pv=None) -> str:
    b = A.build(desk, tkr, f)
    with TV.exact_display(T.spec_full(b.get("spec") or {})):                    # R03-33: a spec/3 preview shows exact values
        return _preview_body(desk, lang, tkr, f, csrf, b, pv)


def _preview_body(desk, lang, tkr, f, csrf, b, pv=None) -> str:
    e = K.esc; o = [f'<h2>{e(x("prev", lang))}</h2>']
    probs = b["problems"] or ([] if b["spec"] is None else A.check(b["spec"], b["case"]))
    if probs:
        return "".join(o) + f'<div class="flash" role="alert"><p><strong>{e(x("err", lang))}</strong></p><ul>' + "".join(f'<li>{e(problem_text(p_, lang))}</li>' for p_ in probs) + "</ul></div>"     # R03-30: the reasons are inside the alert
    spec, case = b["spec"], b["case"]; a = T.engine_assumptions(spec); ev = T.evaluate(spec, case, a); unit = TV.unit_label(spec, lang)
    if spec.get("template") == "cash_per_share":                                    # R03-22: a per-share margin is in currency per share, not in the case's money unit
        unit = f'{spec["currency"]} {"par action" if lang == "fr" else "per share"}'
    has_cp = bool(spec.get("checkpoints"))
    o.append(f'<p><strong>{e(x("stmt", lang))}</strong>{_frtypo.colon(lang)} {e(A.statement_page(spec, lang))}</p>')
    o.append(K.table(x("stmt", lang), ["", ""], [[e(x("ent", lang)), e(spec["entity"])], [e(x("ccy", lang)), e(unit)], [e(x("from", lang)), e(spec["from"])], [e(x("through", lang)), e(spec["through"])], [e(x("cutoff", lang)), e(f["cutoff"] or case.get("information_cutoff") or case.get("as_of"))], [e(x("case", lang)), e(case.get("version"))],
                                                  [e(x("pol", lang)), e(x("pol_v", lang))], [e(x("scope", lang)), e(x("cp_y", lang) if has_cp else x("per_end", lang))]], numeric_from=9))
    au = spec.get("authoring") or {}
    if au.get("obligation") and not au.get("payment_date_supported"):
        o.append(f'<p class="flash" role="status">{e(x("paydate", lang))}</p>')
    bm = ev["binding_margin"]
    if ev["status"] == "UNRESOLVED":
        o.append(f'<p class="chg"><strong>{e(x("missing", lang))}</strong>{_frtypo.colon(lang)} {e(TV.miss_text(ev["missing"], lang))}</p>')
    else:
        o.append(f'<p data-preview-result="{e(ev["status"])}:{e(str(bm))}"><strong>{e(x("res", lang))}</strong>{_frtypo.colon(lang)} {e(TV.x(ev["status"], lang))} · {e(ev["binding_period"])} · {e(TV._n(bm, lang))} {e(unit)}</p>')
    o.append(TV.contract_html(spec, case, ev, lang))
    shadow = T.exact_shadow(spec, case, ev)                                     # R03-32: a legacy answer that the exact calculation contradicts is said so
    for c_ in ev.get("checkpoints") or []:                                    # R03-28 W03: the dated check, from the dated plan engine
        if c_.get("dated"):
            pe = next((p_ for p_ in ev["periods"] if p_["period"] == spec["through"]), {})
            o.append(TV.dated_html(dict(c_, exact_differs=shadow.get(c_["id"])), lang, unit, desk=desk, period_end=pe.get("value")))
    if f.get("tid"):
        o.append(_revision_compare(desk, lang, f, ev, unit, spec))
    g = A.inputs_table(spec); rows = []
    for key, lab in (("SOURCE", "src"), ("INTERPRETATION", "int"), ("ASSUMPTION", "asm")):
        for it in g[key]:
            rows.append([e(x(lab, lang)), f'<span data-input-path="{e(it["path"])}">{e(_input_label(it["path"], lang))}</span>', e(it["value"]), e(TV.tr(it.get("note"), lang) if it.get("note") else ((it.get("ref") or "") + (" · " + it["as_of"] if it.get("as_of") else "")))])
    o.append(K.table(x("input", lang), [x("pol", lang) if False else "", x("input", lang), x("value", lang), x("note", lang)], rows, numeric_from=9))
    unres = [u for u in spec.get("unknowns", []) if u.get("status") != "RESOLVED"]
    if unres:
        o.append(f'<p><strong>{e(x("un", lang))}</strong>{_frtypo.colon(lang)}</p><ul>' + "".join(f'<li>{e(TV.tr(u.get("question"), lang))}</li>' for u in unres[:8]) + "</ul>")
    o.append(f'<p class="flash" role="status">{e(x("ok", lang))}</p>')
    tok = A.derived_token(spec)                                                # R03-30 W02 c: the derived lineage this preview showed
    if tok:
        o.append(f'<p class="mut" data-derived-token="{e(tok)}">{e(rx("dv_tok", lang))}{_frtypo.colon(lang)} {e(tok)}. {e(rx("dv_lead", lang))}</p>')
    if csrf:
        hid = "".join(f'<input type="hidden" name="{e(k)}" value="{K.esc_exact(v)}">' for k, v in f.items() if v and k not in ("dv_tok", "name")) + (f'<input type="hidden" name="dv_tok" value="{K.esc_exact(tok)}">' if tok else "")
        lbl = x("savev", lang) if f["tid"] else x("save", lang)
        nm = f'<p><label for="f-name">{e(x("name", lang))}</label><br><input id="f-name" name="name" value="{K.esc_exact(f.get("name") or "")}" maxlength="160" size="40"></p>'   # R03-48 wj (R0348-WJ-QNAME-01)
        pvh = f'<input type="hidden" name="pv" value="{K.esc_exact(pv)}">' if pv else ""       # R03-52 xj (R0352-XJ-QPRG-01): confirmed once by its id
        o.append(f'<form method="post" action="/question/save?lang={e(lang)}"><input type="hidden" name="csrf" value="{K.esc_exact(csrf)}">{pvh}{hid}{nm}<button>{e(lbl)}</button></form>')
        if pv:
            from v9.delta import qpreview as QP
            o.append(f'<form method="post" action="/question/cancel?lang={e(lang)}"><input type="hidden" name="csrf" value="{K.esc_exact(csrf)}">{pvh}<button class="sec">{e(QP.CANCEL["fr" if lang == "fr" else "en"])}</button></form>')
    return "".join(o)


def _input_label(path, lang) -> str:
    """R03-48 wj (R0348-WJ-QINPUT-01): an engine input path (capex.2027, opening_usable_cash) in words ("Capital spending 2027"); the path
    stays in data-input-path. A path without a known name is shown as it is."""
    from v9.delta import qinverse_view as QIV                                   # the one table of these names (read only here)
    return QIV.label(str(path), lang)


def _dated_summary(ev):
    c_ = next((c for c in ev.get("checkpoints") or [] if c.get("dated")), None)
    if not c_:
        return None
    d = c_["dated"]; od = d.get("order") or {}
    return {"state": d["state"], "paid": d.get("paid_at_due"), "unpaid": d.get("unpaid_at_due"), "first": d.get("first_unpaid"), "receipts": [(r_["id"], r_.get("amount"), r_.get("date")) for r_ in d.get("receipts") or []],
            "order": (od.get("stated") or "UNKNOWN") + "".join(f' {x["earlier"]}→{x["later"]}' for x in od.get("edges") or [])}


def _contract_compare(lang, sp, ev_old, spec_new, ev_new, v) -> str:
    """R03-33 W01: before/after of the calculation contract and the annual conclusion (a migration to spec/3 is previewed before it is saved)."""
    e = K.esc; co, cn = T.contract_of(sp), T.contract_of(spec_new or {})
    cmp_ = T.compare_runs({"base": T._public(ev_old), "search": {}, "queue": {"queue": []}, "precision": ev_old.get("precision"), "contract": co},
                          {"base": T._public(ev_new), "search": {}, "queue": {"queue": []}, "precision": ev_new.get("precision"), "contract": cn})
    res_ = lambda ev_: f'{TV.x(ev_["status"], lang)} · {ev_.get("binding_period") or "—"} · {TV._nx(ev_.get("binding_margin"), lang)}'
    rows = [f'<tr><th>{e(MIG[lang if lang == "fr" else "en"]["c"])}</th><td data-contract-old="{e(co)}">{e(co)}</td><td data-contract-new="{e(cn)}">{e(cn)}</td><td></td></tr>',
            f'<tr><th>{e(MIG[lang if lang == "fr" else "en"]["r"])}</th><td data-annual-old="{e(ev_old["status"])}:{e(str(ev_old.get("binding_margin")))}">{e(res_(ev_old))}</td>'
            f'<td data-annual-new="{e(ev_new["status"])}:{e(str(ev_new.get("binding_margin")))}">{e(res_(ev_new))}</td><td data-annual-delta="{e(str(cmp_.get("margin_delta")))}">{e(TV._nx(cmp_.get("margin_delta"), lang))}</td></tr>']
    for r_ in cmp_["periods"]:
        if r_["old"] != r_["new"]:
            rows.append(f'<tr><td>{e(r_["period"])}</td><td>{e(TV._nx(r_["old"], lang))}</td><td>{e(TV._nx(r_["new"], lang))}</td><td data-period-delta="{e(r_["period"])}:{e(str(r_["delta"]))}">{e(TV._nx(r_["delta"], lang))}</td></tr>')
    M = MIG[lang if lang == "fr" else "en"]
    return (f'<section data-contract-compare="{e(co)}->{e(cn)}"><h3>{e(M["h"])}</h3><div class="tw" role="region" aria-label="{e(M["h"])}" tabindex="0"><table><tr><th></th><th>{e(M["old"].format(v=v))}</th><th>{e(M["new"])}</th><th>{e(M["d"])}</th></tr>{"".join(rows)}</table></div>'
            f'<p class="mut">{e(M["note"] if co != cn else M["same"])}</p></section>')                     # R03-33 fix: inside the scroll container (no page overflow at 375 px)


MIG = {"en": {"h": "Calculation contract and annual conclusion: saved version vs this preview", "c": "Calculation contract", "r": "Conclusion · binding period · margin", "old": "Saved version v{v}", "new": "This preview", "d": "Change (exact)",
              "note": "Saving creates a NEW version under the new contract; the saved version stays exactly as recorded (no reverse migration). Recorded allocation fractions are kept as recorded.",
              "same": "Same calculation contract as the saved version."},
       "fr": {"h": "Contrat de calcul et conclusion annuelle : version enregistrée et cet aperçu", "c": "Contrat de calcul", "r": "Conclusion · période déterminante · marge", "old": "Version enregistrée v{v}", "new": "Cet aperçu", "d": "Écart (exact)",
              "note": "L’enregistrement crée une NOUVELLE version selon le nouveau contrat ; la version enregistrée reste telle quelle (aucune migration inverse). Les fractions de répartition enregistrées sont conservées telles quelles.",
              "same": "Même contrat de calcul que la version enregistrée."}}


def _revision_compare(desk, lang, f, ev_new, unit, spec_new=None) -> str:
    """R03-28 W03 c: a receipt-date change appears in the revision preview, against the saved version, before anything is saved.
    R03-33: the calculation contract and the annual conclusion are compared too (exact differences)."""
    e = K.esc
    try:
        r = TV.store_for(desk).get(f["tid"], int(f["v"]) if (f.get("v") or "").isdecimal() else None)
    except DeltaRefusal:
        return ""
    sp = r["spec"]; cs = TV.store_for(desk).case(sp["case"]["digest"]); ev_old = T.evaluate(sp, cs, T.engine_assumptions(sp))
    cc = _contract_compare(lang, sp, ev_old, spec_new, ev_new, r["version"]) if spec_new is not None else ""
    a, b = _dated_summary(ev_old), _dated_summary(ev_new)
    if a is None and b is None:
        return cc
    fmt = lambda d: ("—" if d is None else f'{TV.dw(d["state"], lang)} · {TV.dw("paid", lang)} {TV._n(d["paid"], lang)} · {TV.dw("unpaid", lang)} {TV._n(d["unpaid"], lang)} · ' + ", ".join(f'{i} {TV._n(am, lang)} @ {dt_ or TV.dw("unknown_date", lang)}' for i, am, dt_ in d["receipts"]) + f' · {TV.dw("ord", lang)} {d.get("order") or "UNKNOWN"}')
    worse = a and b and (a["unpaid"] is not None and b["unpaid"] is not None) and w.q(b["unpaid"]) > w.q(a["unpaid"])      # R03-33: exact comparison
    return cc + (f'<section data-revision-compare="1"><h3>{e(rx("rev_h", lang))}</h3><table><tr><th>{e(rx("rev_v", lang).format(v=r["version"]))}</th><td data-rev-old="{e((a or {}).get("state") or "")}:{e(str((a or {}).get("unpaid")))}">{e(fmt(a))}</td></tr>'
            f'<tr><th>{e(rx("rev_now", lang))}</th><td data-rev-new="{e((b or {}).get("state") or "")}:{e(str((b or {}).get("unpaid")))}"{" class=chg" if worse else ""}>{e(fmt(b))}</td></tr></table><p class="mut">{e(rx("rev_note", lang))}</p></section>')


def _rebase_links(desk, lang, tkr, f) -> str:
    e = K.esc; st = TV.store_for(desk); cur = A.eligibility(desk, tkr, None)
    me = next((r_ for r_ in cur["eligible"] if r_["digest"] == f["case"]), None); later = [r_ for r_ in cur["eligible"] if me and r_["cutoff"] > me["cutoff"]]
    if not later:
        return f'<p class="mut">{e(x("rb_none", lang))}</p>'
    return f'<h3>{e(x("rb_avail", lang))}</h3><ul>' + "".join(f'<li><a href="{e(K.href("/question/rebase", lang, {"tid": f["tid"], "v": f["v"], "to": r_["digest"], "company": tkr}))}">{e(x("rebase", lang))} → {e(r_["version"])} ({e(r_["cutoff"][:19])})</a></li>' for r_ in later) + "</ul>"


def v_rebase(desk, lang, q, csrf=None) -> bytes:
    e = K.esc; tid, v, to, tkr = _q(q, "tid"), _q(q, "v"), _q(q, "to"), _q(q, "company").upper()
    try:
        p = A.rebase_preview(desk, tid, v, to)
    except DeltaRefusal as exc:
        msg = x("rb_badv", lang) if exc.code == "QUESTION_REBASE_VERSION" else K.refusal_line(exc, lang)       # R03-44 yj: French meaning + next action                     # R03-18 F02
        return K.refused(K.shell(lang, x("rb_t", lang), "thesis", f'<p class="flash" role="alert" data-refusal="{e(exc.code)}">{e(msg)}</p>', {}, tkr), exc)     # R03-44 yj: typed status (W02), not 200
    with TV.exact_display(p.get("contract") == "FULL_EXACT"):                     # R03-33: a spec/3 rebase preview shows exact values
        return _v_rebase_body(desk, lang, q, csrf, p, tid, v, to, tkr)


def _v_rebase_body(desk, lang, q, csrf, p, tid, v, to, tkr) -> bytes:
    e = K.esc
    o = [f'<p class="banner">{e(x("rb_note", lang))}</p>', f'<p class="mut" data-contract="{e(p.get("contract") or "")}">{e((T.CONTRACT_LIMITS_FR if lang == "fr" else T.CONTRACT_LIMITS).get(p.get("contract") or "", ""))}</p>', K.table(x("rb_t", lang), ["", ""], [[e(x("rb_from", lang)), e(f'{p["old_case"]["version"]} · {p["old_case"]["cutoff"]}')], [e(x("rb_to", lang)), e(f'{p["new_case"]["version"]} · {p["new_case"]["cutoff"]}')],
                                                                                               [e(x("res", lang)), e(f'{TV.x(p["result_old"]["status"], lang)} {p["result_old"]["binding_period"]} {TV._n(p["result_old"]["binding_margin"], lang)}') + " → " + (e(f'{TV.x(p["result_new"]["status"], lang)} {p["result_new"]["binding_period"]} {TV._n(p["result_new"]["binding_margin"], lang)}') if p["result_new"] else "—")]], numeric_from=9),
         f'<p class="mut">{e(RB_STATEMENT_FR if lang == "fr" and p["statement"] == RB_STATEMENT_EN else p["statement"])}</p>']
    if p["problems"]:
        o.append(f'<p class="flash" role="alert"><strong>{e(x("err", lang))}</strong></p><ul>' + "".join(f'<li>{e(problem_text(p_, lang))}</li>' for p_ in p["problems"]) + "</ul>")
    if p["financial_differences"]:
        o.append(K.table(f'{x("rb_fin", lang)} ({p["financial_count"]})', ["", "", ""], [[e(d_["path"]), e(d_["old"]), e(d_["new"])] for d_ in p["financial_differences"]], numeric_from=9))
    if csrf and not p["problems"]:
        o.append(f'<form method="post" action="/question/rebase/save?lang={e(lang)}"><input type="hidden" name="csrf" value="{K.esc_exact(csrf)}"><input type="hidden" name="tid" value="{K.esc_exact(tid)}"><input type="hidden" name="v" value="{K.esc_exact(v)}"><input type="hidden" name="to" value="{K.esc_exact(to)}"><input type="hidden" name="company" value="{K.esc_exact(tkr)}"><button>{e(x("rb_do", lang))}</button></form>')
    o.append(f'<p><a href="{e(K.href("/thesis", lang, {"company": tkr, "tid": tid, "v": v}))}">{e(x("open", lang))}</a></p>')
    return K.shell(lang, x("rb_t", lang), "thesis", "".join(o), {"tid": tid, "v": v, "to": to, "company": tkr}, tkr)


def save_post(desk, form) -> str:
    tkr = (form.get("company") or "").strip().upper()
    pid = (form.get("pid") or "").strip(); rec = None
    if pid:                                                                        # R03-43 xd (R0343-XD-QLINK-01): asked from a project, the saved
        from v9.delta import rproject as P                                         # question is added to it as an ordinary QUESTION member;
        rec = P.get(desk, pid)                                                     # an unknown or full project refuses before anything is saved
        same = _same_in_project(desk, rec, tkr, form)                              # R03-43 xf2 (IR43-S2-03): the same form posted again (double
        if same is not None:                                                       # click, browser resend) opens the question already saved
            return "/thesis?" + urllib.parse.urlencode({"company": tkr, "tid": same["thesis_id"], "v": same["version"], "pid": pid, "saved": "same"})     # and linked: one question, one link
            # R03-48 wj (R0348-WJ-QSAVE-01): the page says it was already saved and links back to the project
        P._add(P._clone(rec), {"kind": "QUESTION", "id": "\u0000probe"})
    r = A.save(desk, tkr, {k: (form.get(k) or "").strip() for k in FIELDS})
    if rec is not None and not any(m["kind"] == "QUESTION" and m["id"] == r["tid"] and m.get("rev") == r["version"] for m in rec["body"]["members"]):
        P.add_member(desk, rec, {"kind": "QUESTION", "id": r["tid"], "rev": r["version"], "label": r["tid"]})
    return "/thesis?" + urllib.parse.urlencode({"company": tkr, "tid": r["tid"], "v": r["version"], "saved": "1"} | ({"pid": pid} if rec is not None else {}))   # R03-48 wj (R0348-WJ-QSAVE-01)


def _same_in_project(desk, rec, tkr, form):
    """A draft question already in this project whose LATEST version equals what this form would save (journal content rule) and is linked
    here, else None. A revision form (tid) matches only that draft. Reads only.
    R03-43 xf3 (IR43-S3-02): only the latest version counts (a resend of the form that saved it); a form whose content equals an OLDER
    linked version (a revert) takes the normal save path, like the same form without the project (a new version, linked; or QUESTION_STALE)."""
    f = {k: (form.get(k) or "").strip() for k in FIELDS}
    try:
        b = A.build(desk, tkr, f)
    except DeltaRefusal:
        return None
    if b["problems"] or b["spec"] is None:
        return None
    want, st, tid = A.content_digest(b["spec"]), TV.store_for(desk), f.get("tid")
    linked = {}
    for m in rec["body"]["members"]:
        if m["kind"] != "QUESTION" or not str(m["id"]).startswith("Q-") or (tid and m["id"] != tid):
            continue
        linked.setdefault(m["id"], set()).add(m.get("rev"))
    for qid, revs in linked.items():
        try:
            cur = st.get(qid)                                                       # the draft's latest version only
        except DeltaRefusal:
            continue
        if (cur["version"] in revs or None in revs) and A.content_digest(cur["spec"]) == want:
            return cur
    return None


def rebase_post(desk, form) -> str:
    tkr = (form.get("company") or "").strip().upper()
    r = A.rebase_save(desk, form.get("tid", ""), form.get("v", ""), form.get("to", ""))
    return "/thesis?" + urllib.parse.urlencode({"company": tkr, "tid": r["tid"], "v": r["version"]})

# R03-43 xl: French typography (’ and U+00A0 before ; : ! ?) of this module's French display tables; keys, codes and stored records unchanged
from v9.delta import frtypo as _frtypo  # noqa: E402
_frtypo.fr_tables(X, RX, CALC, MIG)
