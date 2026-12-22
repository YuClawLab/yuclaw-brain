"""Material-change inbox page (R03-6 N3): /inbox lists change cards; /inbox?card=CH-n opens one: old answer → new draft,
first changed checkpoint, attributable input changes, controlling passages, separate times, dependents (notebooks, stress
requests, workbook approvals kept historical) and the unaffected comparison, with direct downloads (thesis workbook,
replay bundle, workbook proposal draft). No script; EN/FR."""
from __future__ import annotations

from decimal import Decimal as D

from v9.delta import changes as C, desk as K
from v9.delta.contracts import DeltaRefusal

X = {"en": {"title": "What changed", "lead": "Each card compares two versions of one thesis under the same condition. New results are drafts; nothing here approves or applies anything.",
            "none": "No change card yet.", "kind": "Kind", "thesis": "Thesis", "answer": "Answer", "first": "First changed checkpoint", "open": "open",
            "NEW_DISCLOSURE": "new disclosure", "SOURCE_CORRECTION": "source correction", "METHOD_EXTENSION": "method extension (same information)", "SCENARIO_POLICY_EDIT": "your scenario edit",
            "NO_FINANCIAL_CHANGE": "no financial change", "HOLDS": "holds", "FAILS": "fails", "UNRESOLVED": "unresolved", "old": "Before", "new": "New draft", "margin": "tightest margin",
            "nochange": "No checkpoint changed: the answer is the same; nothing downstream needs recomputing.", "inputs": "Input changes that the result is attributed to",
            "case_in": "case input", "scen_in": "scenario input", "path": "Input", "attr": "Attribution of the margin change (replay steps)", "step": "Step", "passages": "Controlling sources and passages",
            "times": "Times (kept separate)", "cutoff": "information cutoff", "pub": "published / available", "retr": "retrieved", "computed": "computed", "retr_rule": "Retrieval after the cutoff does not prove the page was available at the cutoff.",
            "deps": "What depends on it", "nb": "Notebook", "stress": "Saved stress request", "appr": "Workbook approval", "unaff": "Unaffected comparison",
            "unaff_l": "{t} v{v} ({e}): {s}; result digest {d} unchanged — {r}.", "nodeps": "No saved notebook, stress request or workbook approval is bound to this thesis.",
            "dl": "Downloads", "dl_xlsx": "Thesis workbook (new draft)", "dl_bundle": "Replay bundle (new draft)", "dl_prop": "Workbook proposal draft (template 1)", "back": "All changes",
            "NEW_DRAFT_AVAILABLE": "new draft available — your notebook and weights are unchanged", "CURRENT": "bound to the current version", "unproven": "availability at the cutoff not shown by the source record",
            "watch": "Delivered watch findings (signals, not source changes)", "BOUND_SAME_DOCUMENT": "bound: a case cites this document", "UNBOUND": "unbound: no case cites this document (not attached by topic)"},
     "fr": {"title": "Ce qui a changé", "lead": "Chaque fiche compare deux versions d'une thèse sous la même condition. Les nouveaux résultats sont des ébauches ; rien ici n'approuve ni n'applique quoi que ce soit.",
            "none": "Aucune fiche de changement.", "kind": "Type", "thesis": "Thèse", "answer": "Réponse", "first": "Premier point de contrôle modifié", "open": "ouvrir",
            "NEW_DISCLOSURE": "nouvelle publication", "SOURCE_CORRECTION": "correction de source", "METHOD_EXTENSION": "extension de méthode (même information)", "SCENARIO_POLICY_EDIT": "votre modification de scénario",
            "NO_FINANCIAL_CHANGE": "aucun changement financier", "HOLDS": "tient", "FAILS": "échoue", "UNRESOLVED": "non résolu", "old": "Avant", "new": "Nouvelle ébauche", "margin": "marge la plus serrée",
            "nochange": "Aucun point de contrôle n'a changé : la réponse est la même ; rien en aval n'est à recalculer.", "inputs": "Variables modifiées auxquelles le résultat est attribué",
            "case_in": "variable du cas", "scen_in": "variable du scénario", "path": "Variable", "attr": "Attribution de la variation de marge (étapes du rejeu)", "step": "Étape", "passages": "Sources et passages déterminants",
            "times": "Dates (distinctes)", "cutoff": "date limite d'information", "pub": "publié / disponible", "retr": "récupéré", "computed": "calculé", "retr_rule": "Une récupération après la date limite ne prouve pas que la page était disponible à cette date.",
            "deps": "Ce qui en dépend", "nb": "Carnet", "stress": "Demande de stress enregistrée", "appr": "Approbation de classeur", "unaff": "Comparaison non touchée",
            "unaff_l": "{t} v{v} ({e}) : {s} ; empreinte du résultat {d} inchangée — {r}.", "nodeps": "Aucun carnet, demande de stress ni approbation de classeur n'est lié à cette thèse.",
            "dl": "Téléchargements", "dl_xlsx": "Classeur de thèse (nouvelle ébauche)", "dl_bundle": "Paquet de rejeu (nouvelle ébauche)", "dl_prop": "Ébauche de proposition de classeur (modèle 1)", "back": "Tous les changements",
            "NEW_DRAFT_AVAILABLE": "nouvelle ébauche disponible — votre carnet et ses pondérations sont inchangés", "CURRENT": "lié à la version actuelle", "unproven": "disponibilité à la date limite non établie par la source",
            "watch": "Constats de veille reçus (signaux, pas des changements de source)", "BOUND_SAME_DOCUMENT": "lié : un cas cite ce document", "UNBOUND": "non lié : aucun cas ne cite ce document (pas de rattachement par thème)"}}
REL_FR = {"shares a notebook only": "partage seulement un carnet", "cites a source of this change": "cite une source de ce changement"}


def x(k, lang):
    return X["fr" if lang == "fr" else "en"][k]


def _n(v, lang):
    if v is None:
        return "—"
    try:
        d = D(str(v)).normalize()
    except Exception:
        return str(v)
    return K.num(v, lang, min(3, max(0, -d.as_tuple().exponent)))


def store(desk):
    return C.ChangeStore(desk.root / "changes")


W = {"en": {"bindings": "Source bindings and watch findings: propose a binding and see what it would change (dry run)", "h": "Delivered evidence", "none": "No delivered report on disk.", "absent": "The watch inbox is absent on this machine — nothing was delivered here.", "import": "Process delivered reports (local, bounded)",
            "last": "Last successful processing", "never": "never", "on_disk": "reports on disk", "counts": "Outcome counts", "finding": "Finding", "state": "State", "why": "Reason",
            "note": "A report is research metadata: nothing in it is executed, enabled or approved. A finding recomputes a case only when a declared rule names that exact document and a local copy exists.",
            "RECEIVED": "received", "VALIDATED": "validated", "REFUSED": "refused", "QUARANTINED": "quarantined (instruction-like text)", "UNBOUND": "not linked to a saved question", "SOURCE_PENDING": "source copy pending",
            "DEFERRED_OFFLINE": "deferred (offline)", "CANDIDATE_FACTS": "candidate facts", "NEEDS_INTERPRETATION": "needs interpretation", "NO_FINANCIAL_CHANGE": "no financial change", "COMPUTED_DRAFT": "draft computed",
            "LINKED": "same document as an earlier event", "FAILED_RETRYABLE": "failed — retry possible", "PROCESSED": "processed", "ALREADY_PROCESSED": "already processed"},
     "fr": {"bindings": "Liaisons de sources et constats de veille\u00a0: proposer une liaison et voir ce qu’elle changerait (essai à blanc)", "h": "Preuves reçues", "none": "Aucun rapport reçu sur le disque.", "absent": "La boîte de veille est absente sur cette machine — rien n'a été livré ici.", "import": "Traiter les rapports reçus (local, borné)",
            "last": "Dernier traitement réussi", "never": "jamais", "on_disk": "rapports sur le disque", "counts": "Résultats", "finding": "Constat", "state": "État", "why": "Raison",
            "note": "Un rapport est une métadonnée de recherche : rien n'y est exécuté, activé ni approuvé. Un constat ne recalcule un cas que si une règle déclarée nomme ce document exact et qu'une copie locale existe.",
            "RECEIVED": "reçu", "VALIDATED": "validé", "REFUSED": "refusé", "QUARANTINED": "mis en quarantaine (texte de type instruction)", "UNBOUND": "non lié à une question enregistrée", "SOURCE_PENDING": "copie de la source en attente",
            "DEFERRED_OFFLINE": "reporté (hors ligne)", "CANDIDATE_FACTS": "faits candidats", "NEEDS_INTERPRETATION": "interprétation requise", "NO_FINANCIAL_CHANGE": "aucun changement financier", "COMPUTED_DRAFT": "ébauche calculée",
            "LINKED": "même document qu'un événement antérieur", "FAILED_RETRYABLE": "échec — nouvel essai possible", "PROCESSED": "traité", "ALREADY_PROCESSED": "déjà traité"}}
REASON_FR = [("no declared source rule names this exact document; similar wording or a ticker never triggers recomputation (research candidate)", "aucune règle déclarée ne nomme ce document exact ; un libellé semblable ou un symbole ne déclenche jamais de recalcul (piste de recherche)"),
             ("no local snapshot of this document in the evidence roots: a retrieval item for the operator research tool (no fact is created)", "aucune copie locale de ce document dans les dossiers de preuves : à récupérer par l'outil de recherche de l'opérateur (aucun fait n'est créé)"),
             ("offline mode: retrieval deferred; nothing fetched", "mode hors ligne : récupération reportée ; rien n'a été téléchargé"),
             ("every controlling value", "chaque valeur déterminante est égale au cas actuel ; rien n'est recalculé"),
             ("cited by", "cité par un cas comme source, mais aucune règle d'extraction n'est déclarée : non recalculé (piste de recherche)"),
             ("draft computed from the located snapshot; accepted versions unchanged", "ébauche calculée à partir de la copie trouvée ; versions acceptées inchangées"),
             ("instruction-like text in the report prose; treated as data, not processed further", "texte de type instruction dans le rapport ; traité comme une donnée, non traité davantage")]


# R03-44 yf: importer reasons that carry identifiers (digest prefix, case version, address) keep them verbatim in French
REASON_FR_RE = [(r"^the same bytes \((?P<sha>[0-9a-f]{12}…)\) are already in the current case v(?P<v>\d+), recorded from (?P<url>\S+): another address for the same document creates no new version; nothing recomputed$",
                 "ces mêmes octets ({sha}) figurent déjà dans le cas actuel v{v}, enregistrés depuis {url}\u00a0: une autre adresse pour le même document ne crée aucune nouvelle version\u00a0; rien n’est recalculé"),
                (r"^these bytes from this address are already in the current case v(?P<v>\d+) of every bound thesis; nothing recomputed, no new version$",
                 "ces octets, depuis cette adresse, figurent déjà dans le cas actuel v{v} de chaque thèse liée\u00a0; rien n’est recalculé, aucune nouvelle version"),
                (r"^an earlier interrupted import of this snapshot produced this case version; completed once$",
                 "une importation antérieure interrompue de cette copie a produit cette version du cas\u00a0; achevée une seule fois")]


def reason_text(s_, lang) -> str:
    """The importer's reason as shown: English as recorded; French from the tables, else the recorded text unchanged (never invented)."""
    import re as _re
    if lang != "fr" or not s_:
        return s_ or ""
    for pat, fr in REASON_FR_RE:
        m = _re.match(pat, s_)
        if m:
            return fr.format(**m.groupdict())
    return next((b for a, b in REASON_FR if s_.startswith(a)), s_)


def watch_section(desk, lang, csrf=None) -> str:
    from v9.delta import watch_adapter as WA
    e = K.esc; w_ = W["fr" if lang == "fr" else "en"]; st = WA.status(desk.root)
    rf = lambda s_: reason_text(s_, lang)  # noqa: E731
    o = [f'<section id="watch" aria-labelledby="h-watch"><h2 id="h-watch">{e(w_["h"])}</h2><p class="mut">{e(w_["note"])}</p>']
    if not st["inbox_present"]:
        o.append(f'<p class="banner">{e(w_["absent"])}</p>')
    else:
        last = st["last_successful_import"]
        o.append(f'<p>{e(w_["last"])}{_frtypo.colon(lang)} {e(last["finished_at"] if last else w_["never"])} · {st["reports_on_disk"]} {e(w_["on_disk"])}' +
                 (" · " + e(", ".join(f'{w_.get(k, k)} {v}' for k, v in last["counts"].items() if v and k in w_)) if last else "") + "</p>")
    rows = [[e(f["finding_id"]), e(w_.get(f["state"], f["state"])), e(rf(f.get("reason") or "")) +
             "".join(f' <a href="{e(K.href("/inbox", lang, {"card": d["card_id"]}))}">{e(d["card_id"])}</a>' for d in f.get("drafts") or [] if d.get("card_id"))] for f in st["findings"]]
    if rows:
        o.append(K.table(w_["h"], [w_["finding"], w_["state"], w_["why"]], rows, numeric_from=9))
    elif st["inbox_present"]:
        o.append(f'<p>{e(w_["none"]) if not st["reports_on_disk"] else ""}</p>')
    if csrf and st["inbox_present"]:
        o.append(f'<form method="post" action="/inbox/import?lang={e(lang)}" class="noprint"><input type="hidden" name="csrf" value="{K.esc_exact(csrf)}"><input type="hidden" name="limit" value="20"><button type="submit">{e(w_["import"])}</button></form>')
    o.append(f'<p><a href="{e(K.href("/review/binding", lang, {}))}">{e(w_["bindings"])}</a></p>')   # R03-52 xk (XK-NAV-BINDING-01): the bindings page was linked from nowhere
    o.append("</section>")
    return "".join(o)


def v_inbox(desk, lang, q, csrf=None) -> bytes:
    e = K.esc; st = store(desk); cid = (q.get("card", [""])[0] or "").strip()
    o = [f'<p class="banner">{e(x("lead", lang))}</p>']
    if cid:
        try:
            rec = st.get(cid)
        except DeltaRefusal as exc:
            o.append(f'{K.refusal_html(exc, lang)}'); rec = None
        if rec:
            o.append(render(desk, rec, lang))
            o.append(f'<p><a href="{e(K.href("/inbox", lang, {}))}">{e(x("back", lang))}</a></p>')
            return K.shell(lang, f'{x("title", lang)} — {rec["card"]["thesis_id"]}', "desk", "".join(o), {"card": cid}, None)
    recs = list(reversed(st.records()))
    if not recs:
        o.append(f'<p>{e(x("none", lang))}</p>')
    rows = []
    for r in recs:
        c = r["card"]; fc = c["first_changed"]
        rows.append([f'<a href="{e(K.href("/inbox", lang, {"card": r["card_id"]}))}">{e(r["card_id"])}</a>', e(x(c["kind"], lang)), e(f'{c["thesis_id"]} v{c["old"]["version"]} → v{c["new"]["version"]}'),
                     e(f'{x(c["old"]["status"], lang)} {_n(c["old"]["binding"][1], lang)} → {x(c["new"]["status"], lang)} {_n(c["new"]["binding"][1], lang)}'), e(fc["checkpoint"] if fc else "—")])
    if rows:
        o.append(K.table(x("title", lang), ["", x("kind", lang), x("thesis", lang), f'{x("answer", lang)} ({x("margin", lang)})', x("first", lang)], rows, numeric_from=9))
    o.append(watch_section(desk, lang, csrf))
    return K.shell(lang, x("title", lang), "desk", "".join(o), {}, None)


def note_text(note, c, lang) -> str:
    """R03-52 xj (R0352-XJ-FRTXT-01): the importer's English revision note ('delivered watch finding F → RULE: path old → new; ...') in French
    on a French page when the card has no French note; finding/rule ids, paths and values keep their bytes. Anything else is shown as recorded."""
    import re as _re
    if lang != "fr" or (c.get("revision_note") or {}).get("fr"):
        return note
    m = _re.match(r"^delivered watch finding (\S+) → (\S+): (.*)$", note, _re.S)
    if not m:
        return note
    return f"constat de veille livré {m[1]} → {m[2]}\u00a0: " + "\u00a0; ".join(m[3].split("; "))


def render(desk, rec, lang) -> str:
    e = K.esc; c = rec["card"]; o = []
    o.append(f'<h2>{e(c["thesis_id"])} — <span class="tag">{e(x(c["kind"], lang))}</span></h2>')
    note = (c.get("revision_note") or {}).get("fr" if lang == "fr" else "en") or (c.get("revision_note") or {}).get("en")
    if note:
        o.append(f'<p>{e(note_text(note, c, lang))}</p>')
    ans = lambda s: f'{x(s["status"], lang)} — {s["binding"][0]}: {_n(s["binding"][1], lang)}' + (f' · {s["first_failure"]["id"]}' if s.get("first_failure") else "")
    o.append(K.table(x("answer", lang), ["", x("answer", lang), "version"], [[e(x("old", lang)), e(ans(c["old"])), e(f'v{c["old"]["version"]}')], [e(x("new", lang)), f'<strong>{e(ans(c["new"]))}</strong>', e(f'v{c["new"]["version"]}')]], numeric_from=9))
    o.append(impact_section(desk, c, lang, rec.get("card_id")))
    vlink = K.href("/review/versions", lang, {"tid": c["thesis_id"], "a": c["old"]["version"], "b": c["new"]["version"]})
    o.append(f'<p><a href="{e(vlink)}">{e("Ce qui a changé, et pourquoi (comparaison des versions)" if lang == "fr" else "What changed, and why (version comparison)")}</a></p>')
    fc = c["first_changed"]
    o.append(f'<p class="chg">{e(x("first", lang))}{_frtypo.colon(lang)} {e(fc["checkpoint"])} ({e(fc.get("date") or "")}) {e(_n(fc["old_margin"], lang))} → {e(_n(fc["new_margin"], lang))}</p>' if fc else f'<p>{e(x("nochange", lang))}</p>')
    sv = lambda v: "—" if v is None else str(v)[:80]
    ch = [[e(i["path"]), e(x("case_in", lang)), e(sv(i["old"])), e(sv(i["new"]))] for i in c["case_input_changes"][:14]] + \
         [[e(__import__("v9.delta.review_view", fromlist=["key_label"]).key_label(i["path"], lang)), e(x("scen_in", lang)), e(sv(i["old"])), e(sv(i["new"]))] for i in c["scenario_input_changes"]]   # R03-52 xj
    if ch:
        o.append(f'<details><summary>{e(x("inputs", lang))} ({len(c["case_input_changes"]) + len(c["scenario_input_changes"])})</summary>' + K.table(x("inputs", lang), [x("path", lang), x("kind", lang), x("old", lang), x("new", lang)], ch, numeric_from=9) + "</details>")
    at = c.get("attribution")
    if at:
        ends = sorted(at["total"])
        from v9.delta import thesis_view as TV
        lt = (lambda v: TV.RPFR.get(v, v)) if lang == "fr" else (lambda v: v)
        o.append(K.table(x("attr", lang), [x("step", lang)] + ends, [[e(lt(s_["step"]))] + [e(_n(s_["contribution"][k], lang)) for k in ends] for s_ in at["steps"]]))
    ps = c.get("controlling_passages") or []
    from v9.delta import source_view as _SV
    if ps:
        o.append(f'<h3>{e(x("passages", lang))}</h3><ul class="c">' + "".join(
            f'<li>{e(p.get("title") or p.get("fact_id"))}' + (f' — <span lang="en">“{e(p["quote"])}”</span>' + (" (texte original, anglais)" if lang == "fr" else "") if p.get("quote") else "") +
            (f' <a href="{e(_SV.link_for(lang, p))}">{e(_SV.x("open", lang))}</a>' if p.get("url") else "") + (f' <span class="mut">({e(x("pub", lang))} {e(p["available_at"])})</span>' if p.get("available_at") else "") + "</li>" for p in ps[:8]) + "</ul>")
    t = c["times"]
    rows = [[e(x("old", lang)), e(t["old"]["information_cutoff"] or "—"), e(t["old"]["case_as_of"] or "—")], [e(x("new", lang)), e(t["new"]["information_cutoff"] or "—"), e(t["new"]["case_as_of"] or "—")]]
    o.append(K.table(x("times", lang), ["", x("cutoff", lang), "as of"], rows, numeric_from=9))
    if t["sources"]:
        o.append("<ul>" + "".join(f'<li>{e(s_["title"])}{_frtypo.colon(lang)} {e(x("pub", lang))} {e(s_["published_or_available"] or "—")} · {e(x("retr", lang))} {e(s_["retrieved"] or "—")}</li>' for s_ in t["sources"]) + "</ul>")
    o.append(f'<p class="mut">{e(x("computed", lang))} {e(t["computed_at"])}. {e(x("retr_rule", lang))}' + (f' {e(x("unproven", lang))}{_frtypo.colon(lang)} {e(", ".join(t["unproven_availability"]))}' if t.get("unproven_availability") else "") + "</p>")
    d = c["dependents"]; items = []
    for n in d["notebooks"]:
        items.append(f'<li>{e(x("nb", lang))} <a href="{e(K.href("/notebook", lang, {"nb": n["notebook_id"]}))}">{e(n["notebook_id"])}</a> (v{e(n["bound_version"])} {e(c["thesis_id"])}): {e(x(n["status"], lang))}</li>')
    for s_ in d["stress_requests"]:
        items.append(f'<li>{e(x("stress", lang))} {e(s_["stress_id"])}: {e(s_["status"])}</li>')
    for a in d["workbook_approvals"]:
        items.append(f'<li>{e(x("appr", lang))} {e(a["approval_id"])} ({e(a["proposal_digest"])}…{", FICTIONAL" if a["fictional"] else ""}): {e(a["status"])}</li>')
    from v9.delta import review_view as RV
    ml = RV.matter_links(desk, c["entity"], lang)
    if ml:
        items.append(f'<li>{e("Dossiers de revue" if lang == "fr" else "Review records")}: {ml}</li>')
    o.append(f'<h3>{e(x("deps", lang))}</h3>' + (f'<ul>{"".join(items)}</ul>' if items else f'<p>{e(x("nodeps", lang))}</p>'))
    if d["unaffected"]:
        o.append(f'<h3>{e(x("unaff", lang))}</h3><ul>' + "".join(f'<li>{e(x("unaff_l", lang).format(t=u["thesis_id"], v=u["version"], e=u["entity"], s=x(u["status"], lang), d=u["result_digest"][:12], r=REL_FR.get(u["relation"], u["relation"]) if lang == "fr" else u["relation"]))}</li>' for u in d["unaffected"] if not u["affected"]) + "</ul>")
    tk = c["entity"]; p = {"company": tk, "tid": c["thesis_id"], "v": str(c["new"]["version"])}
    links = [(K.href("/thesis/export", lang, dict(p, kind="xlsx")), x("dl_xlsx", lang)), (K.href("/thesis/export", lang, dict(p, kind="bundle")), x("dl_bundle", lang)),
             (K.href("/thesis", lang, p), c["thesis_id"] + f' v{c["new"]["version"]}')]
    wb = desk.root / "workbooks" / "inbox"
    for f in sorted(wb.glob(f"{tk}_*.xlsx")) if wb.exists() else []:
        try:
            from v9.delta import workbook_view as WV
            WV.build(desk, tk, c["thesis_id"], f.name); links.append((K.href("/workbook/draft", lang, {"company": tk, "tid": c["thesis_id"], "wb": f.name}), f'{x("dl_prop", lang)}{_frtypo.colon(lang)} {f.name}'))
        except DeltaRefusal:
            pass
    o.append(f'<h3>{e(x("dl", lang))}</h3><ul class="c">' + "".join(f'<li><a href="{e(h)}">{e(t_)}</a></li>' for h, t_ in links) + "</ul>")
    return "".join(o)


IX = {"en": {"h": "Why affected — now", "path": "Path", "case": "case inputs", "thesis": "thesis inputs", "meta": "evidence / metadata paths", "res": "result", "nb": "Notebooks",
             "sc": "Saved draft scenarios", "rv": "Review records", "wb": "Workbook proposals", "st": "Saved stress requests", "un": "Unaffected saved questions (recomputed now)", "none": "none",
             "pinned": "pinned — newer draft available (weights and selections unchanged)", "current": "current", "unch": "unchanged since this card", "changed": "CHANGED since this card",
             "basis": "exposure by fund and basis (not a price effect)", "dl": "Download this impact (JSON)", "stale": "stale drafts", "cells": "cells"},
      "fr": {"h": "Pourquoi c'est touché — maintenant", "path": "Chemin", "case": "données du dossier", "thesis": "hypothèses de la thèse", "meta": "chemins de preuves / métadonnées", "res": "résultat", "nb": "Carnets",
             "sc": "Scénarios provisoires enregistrés", "rv": "Dossiers de revue", "wb": "Propositions de classeur", "st": "Demandes de stress enregistrées", "un": "Questions non touchées (recalculées maintenant)", "none": "aucun",
             "pinned": "épinglé — un brouillon plus récent existe (pondérations et sélections inchangées)", "current": "actuel", "unch": "inchangé depuis cette fiche", "changed": "MODIFIÉ depuis cette fiche",
             "basis": "exposition par fonds et par base (pas un effet de prix)", "dl": "Télécharger cet impact (JSON)", "stale": "brouillons périmés", "cells": "cellules"}}


def impact_section(desk, c, lang, card_id=None) -> str:
    from v9.delta import changes as _C
    e = K.esc; L = IX["fr" if lang == "fr" else "en"]
    try:
        im = _C.impact(desk, c)
    except DeltaRefusal as exc:
        return f'<p class="mut">{e(K.refusal_plain(exc, lang))}</p>'
    pth = im["path"]; o = [f'<section aria-labelledby="h-imp"><h3 id="h-imp">{e(L["h"])}</h3>']; C_ = _frtypo.colon(lang)          # R03-52 xj (R0352-XJ-FRTXT-01)
    from v9.delta import review_view as _RV
    o.append(f'<p><strong>{e(L["path"])}</strong>{C_} {e(L["case"])}{C_} {e(", ".join(pth["case_inputs"]) or L["none"])} (+{pth["evidence_or_metadata_paths"]} {e(L["meta"])}) · {e(L["thesis"])}{C_} {e(", ".join(_RV.key_label(k_, lang) for k_ in pth["thesis_inputs"]) or L["none"])} → '
             f'{e(L["res"])}{C_} {e(x(pth["result"]["old"], lang) if pth["result"]["old"] in X["en"] else pth["result"]["old"])} → {e(x(pth["result"]["new"], lang) if pth["result"]["new"] in X["en"] else pth["result"]["new"])}</p>')
    nbs = "".join(f'<li><a href="{e(K.href("/notebook", lang, {"nb": n["notebook_id"]}))}">{e(n["notebook_id"])}</a> — {e(L["pinned"] if n["status"].startswith("PINNED") else L["current"])} · {e(L["basis"])}: '
                  f'{e(", ".join(f"{k}{C_} {v}" for k, v in (n["exposure_by_fund_and_basis"] or {}).items() if v is not None) or "—")} ({e(", ".join(n["snapshot_dates"]))})</li>' for n in im["notebooks"])
    o.append(f'<p><strong>{e(L["nb"])}</strong></p><ul>{nbs or "<li>" + e(L["none"]) + "</li>"}</ul>')
    scs = "".join(f'<li><a href="{e(K.href("/review/scenario", lang, {"id": s_["scenario_id"], "rev": s_["revision"]}))}">{e(s_["name"])}</a> (v{s_["pinned_version"]}) — {e(L["pinned"] if s_["status"].startswith("PINNED") else L["current"])}</li>' for s_ in im["scenarios"])
    o.append(f'<p><strong>{e(L["sc"])}</strong></p><ul>{scs or "<li>" + e(L["none"]) + "</li>"}</ul>')
    rvs = ", ".join(f'<a href="{e(K.href("/review/workspace", lang, {"matter": r_["matter_id"]}))}">{e(r_["matter_id"])}</a>' + (f' ({r_["stale_drafts"]} {e(L["stale"])})' if r_["stale_drafts"] else "") for r_ in im["review_records"])
    o.append(f'<p><strong>{e(L["rv"])}</strong>{C_} {rvs or e(L["none"])}</p>')
    wbs = "".join(f'<li><a href="{e(K.href("/workbook", lang, {"company": c.get("entity") or "", "tid": c["thesis_id"], "wb": w_["workbook"]}))}">{e(w_["workbook"])}</a> — {e(w_["status"])}' +
                  (f' ({w_["cells"]} {e(L["cells"])})' if w_.get("cells") is not None else f' <span class="mut">{e(w_.get("reason", "")[:160])}</span>') + "</li>" for w_ in im["workbook_proposals"])
    o.append(f'<p><strong>{e(L["wb"])}</strong></p><ul>{wbs or "<li>" + e(L["none"]) + "</li>"}</ul>')
    o.append(f'<p><strong>{e(L["st"])}</strong>{C_} ' + e(", ".join(r_["stress_id"] + " — " + r_["status"] for r_ in im["stress_requests"]) or L["none"]) + "</p>")
    uns = ", ".join(f'{e(u["thesis_id"])}{C_} {e(L["unch"] if u["result_unchanged_since_card"] else L["changed"])}' for u in im["unaffected"])
    o.append(f'<p><strong>{e(L["un"])}</strong>{C_} {uns or e(L["none"])}</p>')
    o.append(f'<p><a href="{e(K.href("/inbox/impact.json", lang, {"card": card_id or ""}))}">{e(L["dl"])}</a></p></section>')
    return "".join(o)

# R03-43 xl: French typography (’ and U+00A0 before ; : ! ?) of this module's French display tables; keys, codes and stored records unchanged
from v9.delta import frtypo as _frtypo  # noqa: E402
_frtypo.fr_tables(X, W, IX)
_frtypo.fr_values(REASON_FR)
