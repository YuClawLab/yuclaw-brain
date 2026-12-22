"""Browser page for the controlled funding-plan workbook (V10 R03-16 S3). Projects → a project → "Funding workbook" / "Classeur de
financement": export a template-1 workbook with a chosen editable allowlist; put the returned file in the workspace's returned-workbook
folder (desk/workbooks/inbox); inspect it (nothing is launched or fetched); save one draft. Preview writes nothing."""
from __future__ import annotations

import hashlib
import json

from v9.delta import desk as K, fplan as F, funding_view as FV, project_view as V, research as R, rproject as P, wbfund as WB, workbook_view as WV
from v9.delta.contracts import DeltaRefusal

e = K.esc
T = {"en": {"uncalc": "A copy saved without recalculation (Calculate Now in Excel) stores no calculated result. YUCLAW never uses the spreadsheet’s figures: it recalculates every value from the permitted inputs when the workbook is returned, and shows a missing recalculation as NOT recalculated, never as a verified balance.",
            "copy": "Inspected copy", "h": "Funding workbook", "lead": "Export a controlled workbook for a funding plan, edit only the permitted amounts in a spreadsheet application, put the saved file in the returned-workbook folder and inspect it here. A permitted edit becomes a new draft; it never becomes a verified fact or an accepted real workbook change.",
            "plan": "Plan", "editable": "Editable amounts (choose)", "export": "Export the workbook", "exports": "Exports", "state": "State", "file": "File", "download": "Download", "files": "Returned files (desk/workbooks/inbox)", "inspect": "Inspect", "none": "None.",
            "rules": "Numbers: an amount cell takes a number, or text in the export's language (English 1,234.50; French 1 234,50). At most two decimals: 12.10 or 1.21E1 is accepted; 1.234 and 12.100000000000001 are refused — type a literal value with at most two decimals in a fresh input. Nothing is rounded. A formula in an amount cell is refused. Every other cell is protected: a change anywhere else (an id, label, date, currency, formula or display format, a hidden row, column or sheet, an added cell) refuses the whole file.",
            "edits": "Changed inputs", "raw": "As typed", "norm": "Read as", "old": "Before", "new": "After", "chg": "Change", "ratio": "New/old", "undefined": "undefined (old value is zero)", "result": "Recomputed by YUCLAW", "cache": "Application's cached results", "unit_col": "Unit", "nr_file": "Totals NOT recalculated in this file (it stores no calculated result); the answer above is YUCLAW's own recomputation", "differs": "DIFFERS from YUCLAW's result: ignored, never verified", "matches": "matches the independent result (secondary evidence only)",
            "refused": "Refused: nothing was created", "noedit": "Accepted: no permitted input changed. No draft is written and the export stays open.", "stale": "Stale: the plan or a source context changed since the export. Export a fresh workbook.", "save": "Save as a new draft", "cancel": "Cancel (nothing is written)",
            "cannot": "Plans in this project that this workbook cannot carry (no export is offered for them)", "why": "Why",
            "saved": "Saved", "end_cash": "end cash", "claim": "claim", "display": "displayed (half-even to cents)", "draft": "Draft only. Nothing here reviews a fact, approves a workbook or recommends a transaction.",
            "rules2": "Plans in thousands or millions use template 2: every amount stays in the plan's own unit (30 in USD millions stays 30; nothing is multiplied or divided). Each row shows its unit in a protected Unit column and the sheet states it in a protected English and French header. An amount in thousands accepts at most 5 decimals and an amount in millions at most 8 (exactly a cent); more is refused, never rounded. Typed text follows the export's language (French 1 234,5 with a space, no-break space or narrow no-break space). A changed unit, header or currency refuses the whole file.",
            "unit": "Unit", "tpl": "Template", "amounts_in": "Amounts in", "engine_dp": "Inputs are kept exactly as typed. A plan under the exact calculation contract (semantics/4) is calculated and recorded without rounding; a legacy plan (semantics/1–3) writes results to 6 decimals of the plan's unit: in millions that is to the dollar, in thousands to a tenth of a cent."},
     "fr": {"uncalc": "Une copie enregistrée sans recalcul (Calculer maintenant dans Excel) ne contient aucun résultat calculé. YUCLAW n’utilise jamais les chiffres du tableur\u00a0: il recalcule chaque valeur à partir des entrées permises au retour du classeur et affiche un recalcul manquant comme NON recalculé, jamais comme un solde vérifié.",
            "copy": "Copie inspectée", "h": "Classeur de financement", "lead": "Exporter un classeur contrôlé pour un plan de financement, modifier seulement les montants permis dans un tableur, déposer le fichier enregistré dans le dossier des classeurs retournés et l'inspecter ici. Une modification permise devient un nouveau brouillon ; jamais un fait vérifié ni une modification acceptée d'un classeur réel.",
            "plan": "Plan", "editable": "Montants modifiables (choisir)", "export": "Exporter le classeur", "exports": "Exports", "state": "État", "file": "Fichier", "download": "Télécharger", "files": "Fichiers retournés (desk/workbooks/inbox)", "inspect": "Inspecter", "none": "Aucun.",
            "rules": "Nombres : une cellule de montant reçoit un nombre, ou un texte dans la langue de l'export (anglais 1,234.50 ; français 1 234,50). Deux décimales au plus : 12,10 ou 1.21E1 est accepté ; 1,234 et 12.100000000000001 sont refusés — saisissez une valeur littérale à deux décimales au plus dans une cellule neuve. Rien n'est arrondi. Une formule dans une cellule de montant est refusée. Toutes les autres cellules sont protégées : une modification ailleurs (identifiant, libellé, date, devise, formule ou format d'affichage, ligne, colonne ou feuille masquée, cellule ajoutée) refuse tout le fichier.",
            "edits": "Entrées modifiées", "raw": "Tel que saisi", "norm": "Lu comme", "old": "Avant", "new": "Après", "chg": "Variation", "ratio": "Nouveau/ancien", "undefined": "non défini (ancienne valeur nulle)", "result": "Recalculé par YUCLAW", "cache": "Résultats en cache de l'application", "unit_col": "Unité", "nr_file": "Totaux NON recalculés dans ce fichier (il ne contient aucun résultat calculé)\u00a0; la réponse ci-dessus est le recalcul propre de YUCLAW", "differs": "DIFFÈRE du résultat de YUCLAW\u00a0: ignoré, jamais vérifié", "matches": "concorde avec le recalcul indépendant (indice secondaire seulement)",
            "refused": "Refusé : rien n'a été créé", "noedit": "Accepté : aucune entrée permise n'a changé. Aucun brouillon n'est écrit et l'export reste ouvert.", "stale": "Périmé : le plan ou un contexte source a changé depuis l'export. Exportez un nouveau classeur.", "save": "Enregistrer comme nouveau brouillon", "cancel": "Annuler (rien n'est écrit)",
            "cannot": "Plans de ce projet que ce classeur ne peut pas porter (aucun export n'est proposé pour eux)", "why": "Pourquoi",
            "saved": "Enregistré", "end_cash": "trésorerie finale", "claim": "énoncé", "display": "affiché (demi pair au centime)", "draft": "Provisoire uniquement. Rien ici ne valide un fait, n'approuve un classeur ni ne recommande une opération.",
            "rules2": "Les plans en milliers ou en millions utilisent le modèle 2 : chaque montant reste dans l'unité du plan (30 en millions de dollars US reste 30 ; rien n'est multiplié ni divisé). Chaque ligne indique son unité dans une colonne Unité protégée et la feuille l'énonce dans un en-tête protégé en anglais et en français. Un montant en milliers accepte au plus 5 décimales et un montant en millions au plus 8 (exactement un centime) ; au-delà, c'est refusé, jamais arrondi. Le texte saisi suit la langue de l'export (français 1 234,5 avec une espace, une espace insécable ou une espace fine insécable). Une unité, un en-tête ou une devise modifiés refusent tout le fichier.",
            "unit": "Unité", "tpl": "Modèle", "amounts_in": "Montants en", "engine_dp": "Les entrées sont conservées exactement comme saisies. Un plan selon le contrat de calcul exact (sémantique/4) est calculé et enregistré sans arrondi ; un plan historique (sémantique/1 à 3) inscrit les résultats à 6 décimales de l'unité du plan : en millions, au dollar près ; en milliers, au dixième de centime."}}
CODES_FR = {"WB_PRECISION": "plus de décimales que la cellule n'en permet (rien n'est arrondi)", "WB_UNIT": "unité inconnue, mixte ou incohérente avec l'export (rien n'est converti)",
            "WB_TEMPLATE_MISMATCH": "le modèle indiqué dans le fichier diffère de l'export de confiance", "WB_SIGN": "valeur négative non permise", "WB_NUMBER": "pas un nombre selon la règle de l'export", "WB_EDITABLE_FORMULA": "formule dans une cellule de montant", "WB_FORMULA_CHANGED": "formule modifiée",
            "WB_PROTECTED_CHANGED": "cellule protégée modifiée", "WB_STRUCTURE": "structure modifiée", "WB_DATE_SYSTEM": "système de dates 1904", "WB_FORBIDDEN": "contenu interdit", "WB_UNKNOWN_EXPORT": "export inconnu", "WB_WRONG_FORK": "classeur d'un autre projet",
            "EXPORT_ALREADY_CONSUMED": "export déjà utilisé pour une autre modification ; exportez un nouveau classeur", "WB_STALE": "périmé", "WB_LIMIT": "taille au-delà de la limite", "WB_INVALID": "fichier illisible", "WB_TEMPLATE_UNKNOWN": "modèle inconnu", "WB_TEMPLATE_UNSUPPORTED": "plan non pris en charge par le modèle",
            "WB_CELL_ADDED": "valeur ou formule ajoutée hors des montants modifiables", "WB_CELL_MISSING": "cellule protégée manquante", "WB_FORMAT_CHANGED": "format d'affichage modifié (pourcentage, date, devise ou échelle)",
            "WB_LAYOUT_CHANGED": "lignes, colonnes masquées ou mise en page modifiées", "WB_NAMES": "cellules nommées modifiées", "WB_NAME_SHADOW": "un nom de feuille masque un nom du classeur", "WB_AMBIGUOUS": "adresse de cellule ambiguë ou en double",
            "WB_STYLE": "style de cellule illisible", "WB_REEXPORT_REQUIRED": "export non vérifiable ; exportez un nouveau classeur", "WB_NOT_SAVABLE": "rien à enregistrer ; inspectez de nouveau le fichier",
            "WB_SOURCED_NOT_EDITABLE": "un montant cité ne peut changer que par une révision de sa source ; rien n'a été enregistré"}


# R03-24 (R0324-C01): the reasons WB.supported() gives, in French; an unknown reason is shown as given
WHY_FR = {"semantics/1 plan": "plan semantics/1 : migrez-le d'abord vers semantics/2",
          "money unit must be whole currency units": "l'unité monétaire doit être l'unité entière de la devise (par ex. USD), pas des milliers ni des millions",
          "template 1 covers": "le modèle 1 ne couvre que les réserves d'ouverture, les encaissements, les tirages ou apports en capital avec frais en montant, et les obligations listées",
          "template 2 carries": "le modèle 2 ne porte que des plans en milliers ou en millions ; un plan en unités entières utilise le modèle 1"}


def why_txt(w, lang):
    return next((v for k, v in WHY_FR.items() if w.startswith(k)), w) if lang == "fr" else w


def t(k, lang):
    return T["fr" if lang == "fr" else "en"][k]


def code_txt(code, detail, lang, full=False):
    """A label for one problem of a returned workbook (full=False) or the whole refusal of a request (full=True: in French the shared cause,
    its detail in French where known, and the next action; CODES_FR labels are short problem-list labels)."""
    if lang == "fr" and (code not in CODES_FR or (full and K._fr_code(code)[1])):                                     # R03-40 wb: the shared French meaning, never the bare code
        return K.refusal_line(DeltaRefusal(code, detail or ""), "fr")
    txt = CODES_FR[code] if lang == "fr" else (detail or code)
    return txt + K.next_action(code, lang, lead=(" " if txt.rstrip()[-1:] in ".!?" else ". "))      # R03-40 wb: what to do next, in both languages


def _exports(desk, pid):
    return [r for r in R.ResearchStore(desk.root).current("FUNDING_EXPORT") if r["body"].get("project") == pid]


USED = {"en": {"h": "This export was already used for a different edit", "existing": "Existing draft from this export: {cid} v{crev} (edit {old}).", "proposed": "This file's edit: {new}. It was not saved.",
               "why": "One export produces one draft; a different edit needs a fresh export, so nothing can be saved from this file. Nothing was created.",
               "next": "Next step: export a fresh workbook for this plan, enter this edit there and return that file.", "open": "Open the existing draft", "export": "Export a fresh workbook",
               "same": "Already saved: this same edit is draft {cid} v{crev}. Nothing more can be saved from this file.", "open_saved": "Open the saved draft"},
        "fr": {"h": "Cet export a déjà servi pour une autre modification", "existing": "Brouillon existant issu de cet export : {cid} v{crev} (modification {old}).", "proposed": "Modification de ce fichier : {new}. Elle n’a pas été enregistrée.",
               "why": "Un export produit un seul brouillon ; une autre modification demande un nouvel export, donc rien ne peut être enregistré à partir de ce fichier. Rien n’a été créé.",
               "next": "Étape suivante : exportez un nouveau classeur pour ce plan, saisissez-y cette modification et retournez ce fichier.", "open": "Ouvrir le brouillon existant", "export": "Exporter un nouveau classeur",
               "same": "Déjà enregistré\u00a0: cette même modification est le brouillon {cid} v{crev}. Rien de plus ne peut être enregistré à partir de ce fichier.", "open_saved": "Ouvrir le brouillon enregistré"}}


def consumed_html(desk, lang, pid, ins):
    """R03-44 yi (R0343-XW-06): when the file's export is already CONSUMED by a different edit, the preview says so with both identities
    (the existing draft and this file's edit) and offers the next action instead of a save button that WB.save would refuse
    (EXPORT_ALREADY_CONSUMED). Same edit: a note that saving opens the existing draft, and the button stays (WB.save returns ALREADY_SAVED).
    Returns (html, blocks_save); None when the export is open. Reads only."""
    ex = WB._find_export(desk, ins.get("export_id"))
    b = (ex or {}).get("body") or {}
    if b.get("state") != "CONSUMED":
        return None
    T_ = USED["fr" if lang == "fr" else "en"]; c = b["consumed"]["child"]
    if b["consumed"].get("edit_digest") == ins.get("edit_digest"):
        # R03-52 xw (XW-WB-SAVED-01): the same edit is already a draft; show it as saved with its link and offer no save (none can happen)
        return (f'<p data-wb-consumed="ALREADY_SAVED" data-wb-child="{e(c["id"])}@{c["revision"]}">{e(T_["same"].format(cid=c["id"], crev=c["revision"]))} '
                f'{V.a("/project/funding", lang, T_["open_saved"], pid=pid, plan=c["id"])}</p>', True)
    child = R.ResearchStore(desk.root).get(c["id"], c["revision"]); old = ", ".join(f'{x_["item"]}.{x_["field"]} = {FV.num(x_["new"], lang)}' for x_ in ((child.get("body") or {}).get("derived_from") or {}).get("edits") or [])
    new = ", ".join(f'{x_["cell"]} ({x_["item"]}.{x_["field"]}) = {FV.num(x_["new"], lang)}' for x_ in ins.get("edits") or [])
    return (f'<section role="alert" data-wb-code="EXPORT_ALREADY_CONSUMED" data-wb-child="{e(c["id"])}@{c["revision"]}" data-refusal="EXPORT_ALREADY_CONSUMED"><h3>{e(T_["h"])}</h3>'
            f'<p>{e(T_["existing"].format(cid=c["id"], crev=c["revision"], old=old or "—"))} {V.a("/project/funding", lang, T_["open"], pid=pid, plan=c["id"])}</p>'
            f'<p>{e(T_["proposed"].format(new=new or "—"))}</p><p data-saved>{e(T_["why"])}</p>'
            f'<p data-next-action="EXPORT_ALREADY_CONSUMED">{e(T_["next"])} {V.a("/project/wbfund", lang, T_["export"], pid=pid, plan=b.get("plan", {}).get("id", ""))}</p></section>', True)


def _uncalc(where, lang):
    """R03-52 xw (XW-WB-UNCALC-02): the unrecalculated-copy warning, on the export page and on every return and recovery screen."""
    return f'<p class="warn" role="note" data-uncalc="{e(where)}">{e(t("uncalc", lang))}</p>'


def _copy_line(name, data, lang):
    """R03-52 xw (XW-WB-UNCALC-02): a retry names the exact bytes it inspected, so the person can check it is the intended copy."""
    h = hashlib.sha256(data).hexdigest()
    return f'<p class="mut" data-wb-file-sha256="{h}">{e(t("copy", lang))}{_frtypo.colon(lang)} {e(name)} · SHA-256 <code>{h}</code></p>'


def v_wbfund(desk, lang, q, csrf, flash=None):
    rec = V._pid(desk, q); pid = rec["id"]; st = R.ResearchStore(desk.root)
    out = [f'<h1>{e(t("h", lang))}</h1><p>{e(t("lead", lang))}</p>', f'<p class="banner">{e(t("draft", lang))}</p>', f'<p class="mut" data-rules="1">{e(t("rules", lang))}</p>', f'<p class="mut" data-rules="2">{e(t("rules2", lang))} {e(t("engine_dp", lang))}</p>', _uncalc("export", lang)]
    mine = [(r, WB.template_for(F.plan_body(r))[1]) for r in st.current("FUNDING_PLAN") if r["body"].get("project") == pid]      # R03-31 W01: template 1 or 2 by the plan's own unit
    plans = [r for r, why in mine if not why]
    cannot = [(r, why) for r, why in mine if why]
    if plans:
        pl = V.q1(q, "plan") or plans[0]["id"]; prec = next((r for r in plans if r["id"] == pl), plans[0]); rows = WB._cells_for(F.plan_body(prec)); mu = F.plan_body(prec)["money_unit"]
        boxes = f'<p data-wb-template="{e(WB.template_for(F.plan_body(prec))[0])}" data-wb-unit="{e(mu)}">{e(t("tpl", lang))}{_frtypo.colon(lang)} {e(WB.template_for(F.plan_body(prec))[0])} · {e(t("amounts_in", lang))} <b>{e(mu)}</b></p>' + "".join(f'<label><input type="checkbox" name="ed" value="{K.esc_exact(r_["item"])}"> {e(r_["item"])} — {e(r_["label"])} ({FV.num(r_["amount"], lang)} {e(r_.get("unit") or mu)})</label><br>' for r_ in rows)      # R03-51 xw: each row in its own unit (was the plan's)
        out.append(V.fm("/project/wbfund", lang, V.hid("pid", pid) + f'<label>{e(t("plan", lang))}<select name="plan">' + "".join(f'<option value="{K.esc_exact(r["id"])}"{" selected" if r["id"] == prec["id"] else ""}>{e(r["name"])}</option>' for r in plans) + "</select></label>", csrf, button=t("plan", lang), method="get"))
        out.append(f'<form method="post" action="{e(K.href("/project/wbfund/export", lang, {}))}">{V.hid("csrf", csrf)}{V.hid("pid", pid)}{V.hid("plan", prec["id"])}<fieldset><legend>{e(t("editable", lang))}</legend>{boxes}</fieldset><button>{e(t("export", lang))}</button></form>')
    if cannot:                                                                     # R03-24 (R0324-C01): never hide a plan silently; say why it has no export
        out.append(f'<section data-wb-cannot="{len(cannot)}"><h2>{e(t("cannot", lang))}</h2>' + K.table(t("cannot", lang), [t("plan", lang), t("why", lang)],
                   [[e(f'{r["id"]} v{r["revision"]} — {r["body"].get("label") or ""}'), "<br>".join(f'<span data-wb-why="1">{e(why_txt(w, lang))}</span>' for w in why)] for r, why in cannot], numeric_from=9) + "</section>")
    exs = _exports(desk, pid)
    rows = [[e(r["body"]["export_id"]), e(f'{r["body"]["plan"]["id"]} v{r["body"]["plan"]["revision"]}'), f'<span data-export-state="{e(r["body"]["state"])}">{e(r["body"]["state"])}</span>', V.a("/project/wbfund/file", lang, t("download", lang), pid=pid, ex=r["body"]["export_id"])] for r in exs]
    out.append(K.table(t("exports", lang), ["Id", t("plan", lang), t("state", lang), t("file", lang)], rows, numeric_from=9) if rows else f'<p>{e(t("exports", lang))}{_frtypo.colon(lang)} {e(t("none", lang))}</p>')
    inbox = WV.folders(desk)[0]; files = sorted(p.name for p in inbox.glob("*.xlsx")) if inbox.is_dir() else []
    out.append(f'<section><h2>{e(t("files", lang))}</h2>' + ("<ul class=c>" + "".join(f'<li>{V.a("/project/wbfund", lang, t("inspect", lang), pid=pid, wf=n)} {e(n)}</li>' for n in files) + "</ul>" if files else f'<p>{e(t("none", lang))}</p>') + "</section>")
    wf = V.q1(q, "wf")
    if wf:
        data = None
        try:
            name = WV._safe(wf); data = WV.read_inbox(desk, name, max_bytes=WB.LIMITS["compressed_bytes"])
            ins = WB.inspect(desk, data, name, project=pid)
        except DeltaRefusal as exc:
            out.append(f'<section data-wb-state="REFUSED" data-wb-code="{e(exc.code)}"><h2>{e(t("refused", lang))}</h2><p role="alert">{e(code_txt(exc.code, str(exc).split(": ", 1)[-1], lang, full=True))}</p>'
                       + (_copy_line(wf, data, lang) if data is not None else "") + _uncalc("recovery", lang) + '</section>')
            return FV.shell(lang, t("h", lang), "".join(out) + FV._back(lang, pid), q, flash=flash)
        sec = [f'<section data-wb-state="{e(ins["state"])}"><h2>{e(name)}</h2><p data-wb-template="{e(ins.get("template") or "")}" data-wb-unit="{e(ins.get("money_unit") or "")}">{e(t("tpl", lang))}{_frtypo.colon(lang)} {e(ins.get("template") or "")} · {e(t("amounts_in", lang))} <b>{e(ins.get("money_unit") or "")}</b></p>',
               _copy_line(name, data, lang), _uncalc("recovery" if ins["state"] == "REFUSED" else "return", lang)]
        if ins["state"] == "REFUSED":
            sec.append(f'<p>{e(t("refused", lang))}</p><ul class=c>' + "".join(f'<li data-wb-code="{e(p["code"])}">{e(code_txt(p["code"], p["detail"], lang))}</li>' for p in ins["problems"] + ins["refusals"]) + "</ul>")
        elif ins["state"] == "NO_EDIT":
            sec.append(f'<p>{e(t("noedit", lang))}</p>')
        elif ins["state"] == "STALE":
            sec.append(f'<p data-wb-code="WB_STALE">{e(t("stale", lang))}</p>')
        else:
            mu_ = ins.get("money_unit") or ""                                    # R03-51 xw: an edited row in its own unit (CAD thousands) is not labelled with the plan's
            er = [[e(x["cell"]), e(x.get("unit") or mu_), e(x["raw"] or ""), FV.num(x["normalized"], lang), FV.num(x["old"], lang), FV.num(x["new"], lang), FV.num(x["change"], lang), (FV.num(x["ratio"], lang) if x["ratio"] is not None else e(t("undefined", lang)))] for x in ins["edits"]]
            sec.append(K.table(t("edits", lang) + (f" ({mu_})" if all((x.get("unit") or mu_) == mu_ for x in ins["edits"]) else ""), ["", t("unit_col", lang), t("raw", lang), t("norm", lang), t("old", lang), t("new", lang), t("chg", lang), t("ratio", lang)], er, numeric_from=3))
            o, n = ins["result"]["old"], ins["result"]["new"]
            sec.append(f'<p class="mut" data-precision="{e(n.get("precision") or "")}">{e(FV.t("prec_exact" if n.get("precision") == F.PRECISION_EXACT else "prec_legacy", lang))}</p>')     # R03-32 W01
            sec.append(f'<p data-new-end-cash="{e(n["end_cash"] or "")}">{e(t("result", lang))}{_frtypo.colon(lang)} {e(t("end_cash", lang))} {FV.num(o["end_cash"], lang)} → {FV.num(n["end_cash"], lang)} ({e(t("display", lang))}{_frtypo.colon(lang)} {e(n["end_cash_display"] or "—")}); {e(t("claim", lang))}{_frtypo.colon(lang)} {e(FV.wd(o["claim"], lang))} → {e(FV.wd(n["claim"], lang))}</p>')
            def cw(k, v):                                                         # R03-51 xw (WB-UNCALC on the return screen): absent = NOT recalculated, never "None"
                c = ins["application_caches"].get(k)
                if c is None:
                    return f'{e(k)} — <b data-cache-state="NOT_RECALCULATED">{e(t("nr_file", lang))}</b>'
                return f'{e(k)} {FV.num(c, lang) if WB._OOXML_NUM.match(str(c)) else e(str(c))} — ' + (e(t("matches", lang)) if v.startswith("MATCHES") else f'<b data-cache-state="DIFFERS">{e(t("differs", lang))}</b>')
            sec.append(f'<p data-cache="{e(json.dumps(ins["cache_check"], sort_keys=True))}">{e(t("cache", lang))}{_frtypo.colon(lang)} ' + "; ".join(cw(k, v) for k, v in ins["cache_check"].items()) + "</p>")
            used = consumed_html(desk, lang, pid, ins)                         # R03-44 yi (R0343-XW-06): never offer a save the export will refuse
            if used is not None:
                sec.append(used[0])
            if used is None or not used[1]:
                sec.append(f'<form method="post" action="{e(K.href("/project/wbfund/save", lang, {}))}">{V.hid("csrf", csrf)}{V.hid("pid", pid)}{V.hid("wf", name)}{V.hid("preview_id", ins["preview_id"])}<button>{e(t("save", lang))}</button> {V.a("/project/wbfund", lang, t("cancel", lang), pid=pid)}</form>')
        out.append("".join(sec) + "</section>")
    return FV.shell(lang, t("h", lang), "".join(out) + FV._back(lang, pid), q, flash=flash)


def file(desk, q):
    pid = V.q1(q, "pid"); ex = next((r for r in _exports(desk, pid) if r["body"]["export_id"] == V.q1(q, "ex")), None)
    if ex is None:
        raise DeltaRefusal("WB_UNKNOWN_EXPORT", "no such export in this project")
    data = (WB._folder(desk) / ex["body"]["file"]).read_bytes()
    if WB._sha(data) != ex["body"]["sha256"]:
        raise DeltaRefusal("WB_INVALID", "the exported file no longer matches its record")
    return data, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", ex["body"]["file"]


def post(desk, path, form, multi, lang, csrf):
    try:
        rec = P.get(desk, form["pid"]); pid = rec["id"]; st = R.ResearchStore(desk.root)
        if path == "/project/wbfund/export":
            WB.export(desk, st.history(form["plan"])[-1], project=pid, editable=list(multi.get("ed") or []), lang=lang)
            return ("redirect", K.href("/project/wbfund", lang, {"pid": pid}))
        if path == "/project/wbfund/save":
            name = WV._safe(form["wf"]); data = WV.read_inbox(desk, name, max_bytes=WB.LIMITS["compressed_bytes"]); ins = WB.inspect(desk, data, name, project=pid)
            res = WB.save(desk, ins, form.get("preview_id", ""), project=pid, data=data)        # the exact bytes now in the inbox; the preview binds their digest
            return ("redirect", K.href("/project/funding", lang, {"pid": pid, "plan": res["child"]["id"]}))
        return ("html", 404, b"not found")
    except (DeltaRefusal, ValueError, KeyError, OSError) as exc:
        msg = code_txt(exc.code, str(exc).split(": ", 1)[-1], lang, full=True) if isinstance(exc, DeltaRefusal) else K.refusal_line(DeltaRefusal("INPUT_INVALID", f"the submitted form is incomplete or not valid ({type(exc).__name__}: {(exc.strerror if isinstance(exc, OSError) else str(exc))[:160]}); nothing was saved"), lang)   # an OSError's text can carry a path: only its reason is shown
        return ("html", 409, v_wbfund(desk, lang, {k: [v] for k, v in form.items() if k not in ("csrf",)}, csrf, flash=msg))

# R03-43 xl: French typography (’ and U+00A0 before ; : ! ?) of this module's French display tables; keys, codes and stored records unchanged
from v9.delta import frtypo as _frtypo  # noqa: E402
_frtypo.fr_tables(T, USED)
_frtypo.fr_values(CODES_FR, WHY_FR)
