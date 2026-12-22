"""R03-37 W02: "What must change" — the exact one-input search for a saved question. GET calculates and writes nothing; Save makes a new draft."""
from __future__ import annotations

import urllib.parse

from v9.delta import desk as K, qinverse as Q, thesis as T, thesis_view as TV, workspace as w
from v9.delta.contracts import DeltaRefusal

X = {"en": {"h": "What must change", "lead": "Choose one assumption. The page finds the nearest value to the current one at which this question’s condition holds, keeps everything else fixed, and checks the answer by running the question again. Nothing is saved unless you ask.",
            "var": "Assumption to change", "lo": "Lowest value to try", "hi": "Highest value to try", "inc": "Permitted step (optional; 0.01 of one unit of currency is the smallest)", "cap": "Most recalculations", "go": "Find the value",
            "SOLVED": "A value was found", "ALREADY_SATISFIED": "The condition already holds", "NO_SOLUTION_IN_DOMAIN": "No value in this range works", "UNSUPPORTED_MODEL": "This question is outside the supported model", "UNKNOWN_INPUTS": "An input is missing", "INCOMPLETE_AT_CAP": "The search limit was reached",
            "s_SOLVED": "{v} must be {r} {u}{excl} (now {b}). Run again with that value, the condition holds.", "s_EXCL": "{v} must be {cmp} {r} {u} (now {b}). At exactly {r} the condition is not met, and there is no smallest amount beyond it. State a permitted step to get one amount.",
            "s_ALREADY_SATISFIED": "With {v} = {b} {u} the condition holds. No change is needed, and no smallest amount is claimed.", "s_NO_SOLUTION_IN_DOMAIN": "Between {lo} and {hi} {u}, no permitted value makes the condition hold. The best is {best}. This says nothing outside that range.",
            "s_UNSUPPORTED_MODEL": "The condition cannot be followed exactly over this whole range, so no value is offered. This is not a finding that no value exists.", "s_UNKNOWN_INPUTS": "The condition cannot be decided until these are entered: {miss}.",
            "s_INCOMPLETE_AT_CAP": "The search stopped after {n} recalculations. It claims neither a smallest change nor that no value exists.", "between": "The condition does hold between two permitted amounts. Try a smaller step.", "below": "One permitted step short ({v}) it fails", "below_ok": "One permitted step short ({v}) it also holds", "cont": "Any exact amount is allowed, so there is no next-lower amount to test.",
            "ba": "Before and after", "before": "Now", "after": "With the value found", "period": "Period", "margin": "Margin", "cond": "Condition", "why": "What binds", "nopay": "No scheduled payment is listed in the binding period.", "basis": "Basis", "src": "Source", "assume": "no source recorded",
            "fixed": "Kept fixed", "val": "Value", "unit": "Unit", "origin": "Origin", "SOURCE": "source", "ASSUMPTION": "assumption", "CUSTOMER_INPUT": "your input", "DERIVED": "calculated", "NOT_STATED": "not recorded", "locked": "stated by a source; cannot vary", "save": "Save as a new draft question",
            "savenote": "The original question and its case stay as they are.", "back": "Back to the question", "dom": "Range tried", "scales": "Case unit", "tech": "Technical record", "found": "This draft’s value came from an inverse search", "REPRODUCED": "search rerun: same answer", "NOT_REPRODUCED": "search rerun: different answer", "METHOD_ABSTAINS": "search rerun: the method now abstains (the condition bends both ways in this range); the engine result at the original value is unchanged and the saved value is not contradicted", "REFUSED": "search could not be rerun", "above": "more than", "lessthan": "less than", "HOLDS": "holds", "FAILS": "fails", "UNRESOLVED": "open",
            "method": "How this was checked: the condition was followed in exact straight pieces (pieces: {n}; recalculations: {k}), each confirmed at its ends, its middle and a quarter point. This relies on the condition bending one way only inside the range, as a cash margin that only caps amounts does; a margin that dipped and recovered between the checked points would not be seen. It is not a search of every possible amount."},
     "fr": {"h": "Ce qui doit changer", "lead": "Choisissez une hypothèse. La page cherche la valeur la plus proche de la valeur actuelle pour laquelle la condition de cette question est respectée, garde tout le reste fixe et vérifie la réponse en recalculant la question. Rien n’est enregistré sans votre demande.",
            "var": "Hypothèse à modifier", "lo": "Plus petite valeur à essayer", "hi": "Plus grande valeur à essayer", "inc": "Pas permis (facultatif ; au minimum 0,01 unité de monnaie)", "cap": "Nombre maximal de recalculs", "go": "Trouver la valeur",
            "SOLVED": "Une valeur a été trouvée", "ALREADY_SATISFIED": "La condition est déjà respectée", "NO_SOLUTION_IN_DOMAIN": "Aucune valeur de cette plage ne convient", "UNSUPPORTED_MODEL": "Cette question est hors du modèle pris en charge", "UNKNOWN_INPUTS": "Une donnée manque", "INCOMPLETE_AT_CAP": "La limite de recherche est atteinte",
            "s_SOLVED": "{v} doit être de {r} {u}{excl} (actuellement {b}). Recalculée avec cette valeur, la condition est respectée.", "s_EXCL": "{v} doit être {cmp} {r} {u} (actuellement {b}). À exactement {r}, la condition n’est pas respectée, et il n’existe pas de plus petit montant au-delà. Indiquez un pas permis pour obtenir un montant.",
            "s_ALREADY_SATISFIED": "Avec {v} = {b} {u}, la condition est respectée. Aucun changement n’est nécessaire et aucun plus petit montant n’est affirmé.", "s_NO_SOLUTION_IN_DOMAIN": "Entre {lo} et {hi} {u}, aucune valeur permise ne respecte la condition. La meilleure est {best}. Cela ne dit rien hors de cette plage.",
            "s_UNSUPPORTED_MODEL": "La condition ne peut pas être suivie exactement sur toute cette plage ; aucune valeur n’est donc proposée. Cela ne prouve pas qu’aucune valeur n’existe.", "s_UNKNOWN_INPUTS": "La condition ne peut pas être décidée tant que ces données manquent : {miss}.",
            "s_INCOMPLETE_AT_CAP": "La recherche s’est arrêtée après {n} recalculs. Elle n’affirme ni un plus petit changement ni l’absence de valeur.", "between": "La condition est respectée entre deux montants permis. Essayez un pas plus petit.", "below": "Un pas permis avant ({v}), elle n’est pas respectée", "below_ok": "Un pas permis avant ({v}), elle est aussi respectée", "cont": "Tout montant exact est permis ; il n’y a donc pas de montant inférieur suivant à tester.",
            "ba": "Avant et après", "before": "Actuellement", "after": "Avec la valeur trouvée", "period": "Période", "margin": "Marge", "cond": "Condition", "why": "Ce qui limite", "nopay": "Aucun paiement prévu n’est listé dans la période limitante.", "basis": "Fondement", "src": "Source", "assume": "aucune source enregistrée",
            "fixed": "Gardé fixe", "val": "Valeur", "unit": "Unité", "origin": "Origine", "SOURCE": "source", "ASSUMPTION": "hypothèse", "CUSTOMER_INPUT": "votre donnée", "DERIVED": "calculé", "NOT_STATED": "non enregistrée", "locked": "indiqué par une source ; ne peut pas varier", "save": "Enregistrer comme nouvelle question (brouillon)",
            "savenote": "La question d’origine et son dossier restent inchangés.", "back": "Retour à la question", "dom": "Plage essayée", "scales": "Unité du dossier", "tech": "Données techniques", "found": "La valeur de ce brouillon vient d’une recherche inverse", "REPRODUCED": "recherche refaite : même réponse", "NOT_REPRODUCED": "recherche refaite : réponse différente", "METHOD_ABSTAINS": "recherche refaite : la méthode s’abstient désormais (la condition s’infléchit dans les deux sens sur cette plage) ; le résultat du moteur à la valeur d’origine est inchangé et la valeur enregistrée n’est pas contredite", "REFUSED": "la recherche n’a pas pu être refaite", "above": "supérieur à", "lessthan": "inférieur à", "HOLDS": "respectée", "FAILS": "non respectée", "UNRESOLVED": "ouverte",
            "method": "Méthode de vérification : la condition a été suivie en segments droits exacts (segments : {n} ; recalculs : {k}), chacun confirmé à ses extrémités, en son milieu et au quart. Cela suppose que la condition ne s’infléchisse que dans un seul sens sur la plage, comme une marge de trésorerie qui ne fait que plafonner des montants ; une marge qui baisserait puis remonterait entre les points vérifiés ne serait pas vue. Ce n’est pas une recherche de tous les montants possibles."}}
ERR_FR = {"QINV_CONTRACT": "cette question enregistrée utilise un ancien contrat de calcul ; enregistrez d’abord une nouvelle version selon le contrat exact complet", "QINV_VARIABLE": "ce montant est indiqué par une source, ou son origine n’est pas enregistrée ; seule une hypothèse ou votre propre donnée peut varier",
          "QINV_INPUT": "vérifiez les nombres saisis : chiffres 0 à 9, limite haute au moins égale à la limite basse, pas d’au moins un centime, limite de 1 à 400", "QINV_STALE": "la question ou la recherche a changé depuis l’affichage ; relancez la recherche (rien n’a été enregistré)", "QINV_NOT_SAVABLE": "seule une valeur trouvée et vérifiée peut être enregistrée ; rien n’a été enregistré"}
PARTS = {"opening_usable_cash": ("Opening cash", "Trésorerie d’ouverture"), "operating_cash": ("Operating cash", "Trésorerie d’exploitation"), "capex": ("Capital spending", "Investissements"), "interest_override": ("Cash interest", "Intérêts payés"), "additional_principal": ("Additional principal due", "Principal supplémentaire dû"),
         "distributions": ("Distributions", "Distributions"), "eligible_project_capex": ("Eligible project spending", "Investissements de projet admissibles"), "project_release": ("Project-fund release", "Déblocage des fonds de projet"), "debt_service_release": ("Debt-service reserve applied", "Réserve de service de la dette utilisée"),
         "opening_reserved": ("Opening restricted cash", "Trésorerie affectée d’ouverture"), "share_issuance": ("Shares issued", "Actions émises")}
e = K.esc


def label(path, lang):
    root, *rest = path.split("."); return " ".join([PARTS.get(root, (root, root))[lang == "fr"]] + rest)


def _q(q, k):
    return (q.get(k, [""])[0] or "").strip()


def _num(v, lang):
    from v9.delta.project_view import num
    return "—" if v is None else TV._nx(v, lang) if w.is_rational_str(v) else num(v, lang)


def _in(v, lang):
    return "".join(v.split()).replace(",", ".") if lang == "fr" else v                      # every kind of space, no-break ones included


def result_html(res, lang, save="") -> str:
    x = X["fr" if lang == "fr" else "en"]; v = res["variable"]; o = res["outcome"]; n = lambda t: _num(t, lang); d = res["domain"]      # noqa: E731
    key = "s_EXCL" if o == "SOLVED" and res["bound"] == "EXCLUSIVE" else "s_" + o
    st = x[key].format(v=label(v["path"], lang), r=n(res.get("required")), u=v["unit"], b=n(v["value"]), excl="", cmp=x["above"] if res.get("direction") == "INCREASE" else x["lessthan"], lo=n(d["lower"]), hi=n(d["upper"]), best=n((res.get("best") or {}).get("value")),
                       miss=TV.miss_text(res.get("missing") or [], lang), n=res["evaluations"])
    out = [f'<section data-qinverse="{o}" data-required="{e(str(res.get("required") or ""))}"><h2>{e(x[o])}</h2><p class="{"chg" if o == "SOLVED" else ""}">{e(st)}</p><p class="mut">{e(x["dom"])}: {e(n(d["lower"]))} – {e(n(d["upper"]))} {e(v["unit"])} · {e(x["scales"])}: {e(str(res["case_unit"]))}</p>']
    if res.get("method"):                                                                  # R03-42 we: the solver's assumption is stated with its answer
        out.append(f'<p class="mut" data-method="{e(res["method"]["assumption"])}">{e(x["method"].format(n=res["method"]["pieces"], k=res["method"]["checked_points"]))}</p>')
    if (res.get("best") or {}).get("holds_only_between_permitted_amounts"):
        out.append(f'<p data-between="1">{e(x["between"])}</p>')
    b = res.get("nearest_permitted_short_of_it")
    if b:
        out.append(f'<p data-below="{e(b["value"])}|{"HOLDS" if b["holds"] else "FAILS"}">{e(x["below_ok" if b["holds"] else "below"].format(v=n(b["value"])))}.</p>')
    elif o == "SOLVED" and d["kind"] == "CONTINUOUS":
        out.append(f'<p class="mut" data-below="NONE">{e(x["cont"])}</p>')
    aft = (res.get("after") or (res.get("best") or {}).get("state") or {}); ap = {r["period"]: r for r in aft.get("periods") or []}; rows = []
    for r in res["before"]["periods"]:
        a = ap.get(r["period"], {}); w2 = lambda z: "—" if not z else f'{e(n(z.get("margin")))} <small>({e(x["HOLDS" if z.get("holds") else "FAILS"] if z.get("holds") is not None else x["UNRESOLVED"])})</small>'      # noqa: E731
        rows.append([e(r["period"]), w2(r), w2(a)])
    out.append(K.table(x["ba"], [x["period"], f'{x["margin"]}: {x["before"]}', f'{x["margin"]}: {x["after"]}'], rows))
    out.append(f'<h3>{e(x["why"])}: {e(str(res["before"]["binding_period"]))}</h3>')
    bb = res.get("binding_after") or res.get("binding_basis") or []
    out.append("<ul>" + "".join(f'<li data-binding="{e(p["key"])}">{e(K.L(p["label"], lang))}: {e(n(p["amount"]))} — {e(x["basis"])}: {e(p["basis"] or x["assume"])}' + (f' · {e(x["src"])}: {e(p["source"].get("fact_id") or p["source"].get("url") or "")}' if p.get("source") else "") + "</li>" for p in bb) + "</ul>" if bb else f'<p>{e(x["nopay"])}</p>')
    out.append(f'<details><summary>{e(x["fixed"])} ({len(res["fixed"])})</summary>' + K.table(x["fixed"], [K.t("item", lang), x["val"], x["unit"], x["origin"]], [[e(label(f["path"], lang)), e(n(f["value"])), e(f["unit"]), e(x.get(f["origin"], f["origin"]))] for f in res["fixed"]], numeric_from=9) + "</details>")
    return "".join(out) + save + "</section>"


def v_inverse(desk, lang, q, csrf="", flash=None) -> bytes:
    x = X["fr" if lang == "fr" else "en"]; tid = _q(q, "tid"); st = TV.store_for(desk); ver = _q(q, "v"); rec = st.get(tid, int(ver) if ver.isdecimal() else None); spec = rec["spec"]; case = st.case(spec["case"]["digest"]); tkr = spec["entity"]
    out = [f'<p>{e(x["lead"])}</p><p><b>{e(K.L(spec.get("question") or {}, lang) or tid)}</b> — v{rec["version"]} · <code>{e(spec["schema"])}</code></p>']
    try:
        vs = Q.variables(spec, case)
    except DeltaRefusal as exc:
        vs = []; flash = ERR_FR.get(exc.code) or K.refusal_line(exc, "fr") if lang == "fr" else K.refusal_line(exc, lang, en_text=str(exc).split(": ", 1)[-1])
    cur = _q(q, "p"); hid = f'<input type="hidden" name="lang" value="{lang}"><input type="hidden" name="tid" value="{K.esc_exact(tid)}"><input type="hidden" name="v" value="{rec["version"]}">'
    f = {"lo": _q(q, "lo"), "hi": _q(q, "hi"), "inc": _q(q, "inc"), "cap": _q(q, "cap") or "200"}
    if vs:
        opts = "".join(f'<option value="{K.esc_exact(a["path"])}"{" selected" if a["path"] == cur else ""}{"" if a["may_vary"] else " disabled"}>{e(label(a["path"], lang))} = {e(_num(a["value"], lang))} {e(a["unit"])}{"" if a["may_vary"] else " — " + e(x["locked"])}</option>' for a in vs)
        out.append(f'{K.prg_open("/question/inverse", lang, cls="noprint")}{hid}<label>{e(x["var"])}<select name="p">{opts}</select></label><div class="grid">' + "".join(f'<label>{e(x[k])}<input name="{k}" value="{K.esc_exact(v)}" inputmode="decimal" autocomplete="off" maxlength="40"></label>' for k, v in f.items()) + f'</div><button name="go" value="1">{e(x["go"])}</button></form>')
    if vs and _q(q, "go"):
        try:
            with TV.exact_display(True):
                res = Q.solve(spec, case, cur, _in(f["lo"], lang), _in(f["hi"], lang), increment=_in(f["inc"], lang), cap=f["cap"]); save = ""
                if res["outcome"] == "SOLVED" and res["bound"] == "INCLUSIVE":
                    tok = Q.result_token({"thesis_id": tid, "version": rec["version"], "spec_digest": rec["spec_digest"]}, res)
                    save = f'<form method="post" action="/question/inverse/save?lang={lang}" class="noprint"><input type="hidden" name="csrf" value="{K.esc_exact(csrf)}">{hid}<input type="hidden" name="p" value="{K.esc_exact(cur)}"><input type="hidden" name="token" value="{tok}">' + "".join(f'<input type="hidden" name="{k}" value="{K.esc_exact(_in(v, lang) if k != "cap" else v)}">' for k, v in f.items()) + f'<button>{e(x["save"])}</button> <span class="mut">{e(x["savenote"])}</span></form>'
                out.append(result_html(res, lang, save))
        except DeltaRefusal as exc:
            out.append(f'<p class="flash" role="alert" data-qinverse="REFUSED">{e((ERR_FR.get(exc.code) or K.refusal_line(exc, "fr")) if lang == "fr" else K.refusal_line(exc, lang, en_text=str(exc).split(": ", 1)[-1]))}</p>')
    try:
        st0 = T.evaluate(spec, case, T.engine_assumptions(spec))["status"]
    except DeltaRefusal:
        st0 = "UNRESOLVED"
    out.append(journey_html(tkr, tid, rec["version"], spec, st0, lang, here="/question/inverse"))
    out.append(f'<p><a href="{e(K.href("/thesis", lang, {"company": tkr, "tid": tid, "v": rec["version"]}))}">{e(x["back"])}</a></p>')
    return K.shell(lang, x["h"], "thesis", "".join(out), dict(q, company=[tkr]), tkr, flash)


def save_post(desk, form) -> str:
    r = Q.save(desk, form.get("tid", ""), int(form["v"]) if str(form.get("v", "")).isdecimal() else None, form.get("p", ""), form.get("lo"), form.get("hi"), form.get("inc"), form.get("cap"), form.get("token", ""))
    return "/thesis?" + urllib.parse.urlencode({"company": r["spec"]["entity"], "tid": r["thesis_id"], "v": r["version"]})


J = {"en": {"h": "From this result to a next step", "lead": "The existing tools for this question, in the order they are usually used. Each opens the same saved version; nothing is saved by following a link.",
            "cx": "Counterexample", "cx_base": "The current inputs are themselves the counterexample: see what fails and what would restore it", "cx_grid": "The tested combination that fails, and what would restore it", "cx_wb": "Counterexample formula workbook",
            "bind": "Binding condition", "bind_q": "The period that binds, with the payments due in it and their sources", "bind_t": "Where the cash runs short, account by account",
            "rec": "Recovery", "rec_inv": "What one assumption must become (exact search)", "rec_set": "Combinations of the listed levers and timing stress",
            "next": "Next evidence", "next_q": "Open questions on this page, ordered by whether they can switch the answer", "next_p": "Evidence priority: what each open question could change",
            "q": "The question and its result", "none_inv": "earlier calculation contract: save a new version to use the exact search"},
     "fr": {"h": "De ce résultat à une prochaine étape", "lead": "Les outils existants pour cette question, dans l’ordre habituel d’utilisation. Chacun ouvre la même version enregistrée ; suivre un lien n’enregistre rien.",
            "cx": "Contre-exemple", "cx_base": "Les données actuelles sont elles-mêmes le contre-exemple : voir ce qui échoue et ce qui le rétablirait", "cx_grid": "La combinaison testée qui échoue, et ce qui la rétablirait", "cx_wb": "Classeur de formules du contre-exemple",
            "bind": "Condition limitante", "bind_q": "La période qui limite, avec les paiements dus et leurs sources", "bind_t": "Où la trésorerie manque, compte par compte",
            "rec": "Rétablissement", "rec_inv": "Ce qu’une hypothèse doit devenir (recherche exacte)", "rec_set": "Combinaisons des leviers listés et stress de calendrier",
            "next": "Prochains éléments de preuve", "next_q": "Questions ouvertes de cette page, classées selon qu’elles peuvent changer la réponse", "next_p": "Priorité des éléments de preuve : ce que chaque question ouverte pourrait changer",
            "q": "La question et son résultat", "none_inv": "ancien contrat de calcul : enregistrez une nouvelle version pour utiliser la recherche exacte"}}


def journey_html(tkr, tid, version, spec, status, lang, *, here="/thesis", grid_witness=False) -> str:
    """R03-38 W04: from a failed or undecided question to its counterexample, binding condition, recovery tools and next evidence.
    Links only to existing pages of the same saved version; it computes nothing. A question that holds gets no block."""
    if status == "HOLDS":
        return ""
    j = J["fr" if lang == "fr" else "en"]; kq = {"company": tkr, "tid": tid, "v": version}; th = lambda a: ("" if here == "/thesis" else K.href("/thesis", lang, kq)) + "#" + a      # noqa: E731
    a = lambda h, txt, k: f'<a data-journey-link="{k}" href="{e(h)}">{e(txt)}</a>'      # noqa: E731
    full = T.spec_full(spec); inv = K.href("/question/inverse", lang, {"tid": tid, "v": version})
    rows = [(j["cx"], [a(th("h-b"), j["cx_base"] if status == "FAILS" else j["cx_grid"], "counterexample")] + ([a(K.href("/thesis/export", lang, dict(kq, kind="cx")), j["cx_wb"], "counterexample-workbook")] if grid_witness else [])),
            (j["bind"], ([a(inv, j["bind_q"], "binding")] if full and here != "/question/inverse" else []) + [a(K.href("/thesis/trace", lang, kq), j["bind_t"], "trace")]),
            (j["rec"], ([a(inv, j["rec_inv"], "inverse")] if full and here != "/question/inverse" else [] if full else [f'<span class="mut">{e(j["none_inv"])}</span>'])
             + ([a(th("h-ts"), j["rec_set"], "recovery")] if len((spec.get("domain") or {}).get("axes") or []) >= 2 else [])),          # the stress section exists only with two tested axes
            (j["next"], [a(th("h-n"), j["next_q"], "next-evidence")] + ([a(K.href("/thesis/priority", lang, kq), j["next_p"], "priority")] if here != "/thesis/priority" else []))]
    if here != "/thesis":
        rows.insert(0, (j["q"], [a(K.href("/thesis", lang, kq), f"{tid} v{version}", "question")]))
    return (f'<nav class="noprint" data-journey="{e(status)}" aria-label="{e(j["h"])}"><h3>{e(j["h"])}</h3><p class="mut">{e(j["lead"])}</p><ul class="c">'
            + "".join(f'<li><strong>{e(h)}</strong>: ' + " · ".join(v) + "</li>" for h, v in rows if v) + "</ul></nav>")


def witness_html(spec, case, lang, desk=None) -> str:
    """On a question made by this search: where its value came from, and whether the search gives it again. R03-42 we: when the source
    question has a later version, the found value is marked stale (it was searched on the older version) with the same search on the latest."""
    wi = spec.get("inverse_witness")
    if not wi:
        return ""
    x = X["fr" if lang == "fr" else "en"]; r = Q.replay(spec, case); src = wi.get("source") or {}; stale = ""
    if desk is not None and src.get("thesis_id"):
        try:
            latest = TV.store_for(desk).get(src["thesis_id"])["version"]
        except (DeltaRefusal, KeyError, ValueError, TypeError):
            latest = None
        if latest is not None and int(latest) > int(src.get("version") or 0):
            d = wi.get("domain") or {}; href = K.href("/question/inverse", lang, {"tid": src["thesis_id"], "v": latest, "p": wi["variable"], "lo": d.get("lower") or "", "hi": d.get("upper") or "", "inc": d.get("increment") or "", "cap": str(wi.get("cap") or ""), "go": "1"})
            msg = (f"Valeur périmée\u00a0: {src['thesis_id']} a maintenant la version {latest}\u00a0; cette valeur a été trouvée sur la version {src.get('version')} et n’est pas recalculée ici." if lang == "fr" else
                   f"Stale value: {src['thesis_id']} now has version {latest}; this value was found on version {src.get('version')} and is not recalculated here.")
            stale = f'<p class="flash" role="status" data-inverse-stale="NEWER_VERSION">{e(msg)} <a href="{e(href)}">{e("Relancer la même recherche sur la dernière version" if lang == "fr" else "Run the same search on the latest version")}</a></p>'
    return stale + f'<p class="mut" data-inverse-witness="{e(r["state"])}">{e(x["found"])}: {e(label(wi["variable"], lang))} {e(_num(wi["baseline_value"], lang))} → {e(_num(wi["required"], lang))} ({e(str(src.get("thesis_id")))} v{e(str(src.get("version")))}) · {e(x[r["state"]])}</p>'

# R03-43 xl: French typography (’ and U+00A0 before ; : ! ?) of this module's French display tables; keys, codes and stored records unchanged
from v9.delta import frtypo as _frtypo  # noqa: E402
_frtypo.fr_tables(X, J)
_frtypo.fr_values(ERR_FR)
