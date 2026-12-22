"""Bind an existing question's citation to typed source context (V10 R03-15 S4), next to the evidence page. Preview and
check write nothing; saving works only in an isolated workspace (a copy), never on the real desk. The result appears on the
evidence page, its gap list, trace and JSON through evidence.completeness. Nothing here reviews or accepts a fact."""
from __future__ import annotations

import json

from v9.delta import citectx as CX, citedby as CBY, ctxbind as CB, desk as K, evidence as E, evidence_view as EV, research as R, thesis_view as TV, workspace as w
from v9.delta.contracts import DeltaRefusal

e = K.esc
T = {"en": {"h": "Source context of a citation (draft association)", "lead": "Choose one citation of this question. The page shows what its pinned document states about the exact cell — entity, currency, scale, measure, date or period, payment bucket — and where each comes from. You state what the question means; the check compares the two. It is a draft: not a fact review and not an acceptance.",
            "not_iso": "This desk is not an isolated copy: you can preview and check, but nothing can be saved here.", "cits": "Citations of this question", "prop": "What the source states about this cell", "field": "Field", "state": "State", "value": "Value", "origin": "Where it comes from",
            "mapping": "Entity identifier stated by the same document", "no_mapping": "The document does not state its own identifier and name in one place: no mapping is proposed.", "use_map": "Use this document-stated mapping", "req": "What the question means (your statement)",
            "entity": "Entity name", "consol": "Scope", "currency": "Currency", "measure": "Measure (concept)", "ptype": "Point in time or period", "start": "Period start", "end": "Date or period end", "bucket": "Payment bucket (year)", "check": "Preview the check", "save": "Save the association (new version)",
            "cancel": "Cancel (nothing is saved)", "result": "Check result", "saved": "Saved associations of this question", "reopen": "Open", "revise": "Revise", "abstain": "No association can be drafted", "back": "Back to the evidence page", "codes": "Technical details",
            "CONSOLIDATED": "consolidated group", "ENTITY_SPECIFIC": "one legal entity", "POINT": "point in time", "DURATION": "period", "fict": "", "dependents": "Drafts that recorded this association", "proj": "Keep with project (optional; its package will carry it)"},
     "fr": {"h": "Contexte source d'une citation (association provisoire)", "lead": "Choisissez une citation de cette question. La page montre ce que son document épinglé indique pour la cellule exacte — entité, devise, échelle, mesure, date ou période, tranche d'échéance — et d'où chaque élément provient. Vous indiquez ce que vise la question ; la vérification compare les deux. C'est un brouillon : ni une validation de fait, ni une acceptation.",
            "not_iso": "Ce bureau n'est pas une copie isolée : vous pouvez prévisualiser et vérifier, mais rien ne peut être enregistré ici.", "cits": "Citations de cette question", "prop": "Ce que la source indique pour cette cellule", "field": "Champ", "state": "État", "value": "Valeur", "origin": "Provenance",
            "mapping": "Identifiant d'entité indiqué par le même document", "no_mapping": "Le document n'indique pas son identifiant et son nom au même endroit : aucune correspondance n'est proposée.", "use_map": "Utiliser cette correspondance indiquée par le document", "req": "Ce que vise la question (votre énoncé)",
            "entity": "Nom de l'entité", "consol": "Périmètre", "currency": "Devise", "measure": "Mesure (concept)", "ptype": "Instant ou période", "start": "Début de période", "end": "Date ou fin de période", "bucket": "Tranche d'échéance (année)", "check": "Prévisualiser la vérification", "save": "Enregistrer l'association (nouvelle version)",
            "cancel": "Annuler (rien n'est enregistré)", "result": "Résultat de la vérification", "saved": "Associations enregistrées pour cette question", "reopen": "Ouvrir", "revise": "Réviser", "abstain": "Aucune association ne peut être rédigée", "back": "Retour à la page des sources", "codes": "Détails techniques",
            "CONSOLIDATED": "groupe consolidé", "ENTITY_SPECIFIC": "une entité juridique", "POINT": "instant", "DURATION": "période", "fict": "", "dependents": "Brouillons qui ont enregistré cette association", "proj": "Rattacher au projet (facultatif ; son dossier l'emportera)"}}
ABST = {"en": {"NO_DOCUMENT": "the citation's pinned document is not in this archive (or no hash is pinned); nothing is checked against another file", "AMBIGUOUS_PASSAGE": "the quoted passage matches several cells; one exact cell is required", "NO_CELL": "the quoted passage was not located in one cell", "AMBIGUOUS_CITATION": "this fact id is cited more than once in this question version; exactly one citation is required"},
        "fr": {"NO_DOCUMENT": "le document épinglé de la citation n'est pas dans cette archive (ou aucune empreinte n'est épinglée) ; rien n'est vérifié contre un autre fichier", "AMBIGUOUS_PASSAGE": "le passage cité correspond à plusieurs cellules ; une cellule exacte est requise", "NO_CELL": "le passage cité n'a pas été localisé dans une seule cellule", "AMBIGUOUS_CITATION": "cet identifiant de fait est cité plusieurs fois dans cette version de la question ; une seule citation est requise"}}


def t(k, lang):
    return T["fr" if lang == "fr" else "en"][k]


def q1(q, k, d=""):
    v = q.get(k)
    return v[0] if isinstance(v, list) and v else (v if isinstance(v, str) else d)


def request_from(q) -> dict:
    req = {}
    if q1(q, "en_name").strip():
        req["entity"] = {"name": q1(q, "en_name").strip(), "consolidation": q1(q, "en_scope") or "CONSOLIDATED"}
    if q1(q, "cur").strip():
        req["currency"] = q1(q, "cur").strip().upper()
    if q1(q, "meas").strip():
        req["measure"] = q1(q, "meas").strip()
    if q1(q, "pend").strip():
        req["period"] = {"type": q1(q, "ptype") or "POINT", "end": q1(q, "pend").strip()} | ({"start": q1(q, "pstart").strip()} if q1(q, "pstart").strip() else {})
    if q1(q, "bucket").strip():
        req["payment_bucket"] = q1(q, "bucket").strip()
    return req


def _fields_table(lang, pr):
    rows = []
    for f in CB.FIELDS:
        fx = pr["fields"].get(f) or {}
        vals = "; ".join(EV.prop_value(f, c["value"], lang) for c in fx.get("candidates") or []) or "—"       # R03-49 lead: display names
        orgs = "; ".join(sorted({EV.CXT["fr" if lang == "fr" else "en"].get(c["origin"], c["origin"]) for c in fx.get("candidates") or []})) or EV.CXT["fr" if lang == "fr" else "en"]["NOT_STATED"]
        rows.append([e(EV.prop_field(f, lang)), f'<span data-prop-field="{e(f)}" data-prop-state="{e(fx.get("state"))}">{e(EV.prop_state(fx.get("state"), lang))}</span>', e(vals), e(orgs)])
    return K.table(t("prop", lang), [t("field", lang), t("state", lang), t("value", lang), t("origin", lang)], rows, numeric_from=9)


QTY_OK = ("COMPATIBLE", "COMPATIBLE_UNDER_SIGN_CONVENTION", "COMPATIBLE_UNDER_TAGGED_SIGN", "DASH_ZERO_BY_PINNED_CONVENTION")
QTY_T = {"en": "The number in this cell is not established for this citation: {s}. The context fields above do not settle it.",
         "fr": "Le nombre de cette cellule n’est pas établi pour cette citation\u00a0: {s}. Les champs de contexte ci-dessus ne le règlent pas."}


def _quantity_line(lang, q) -> str:
    """R03-44 yf (XA-INT-MC2-MC4): the check's own quantity reading (scale and sign read from the table) was computed but never shown, so a
    cell whose amount has the opposite sign, or does not match at the stated scale, read as SUPPORTED. Display only: the stored check
    state and digest are unchanged."""
    if not q or not q.get("state") or q["state"] in QTY_OK and not q.get("unresolved"):
        return ""
    L_ = "fr" if lang == "fr" else "en"; lab = (EV.X[L_].get("states") or {}).get(q["state"]) or (EV.X[L_].get("gap") or {}).get(q["state"]) or q["state"]
    return f'<p class="una" role="status" data-quantity-state="{e(q["state"])}">{e(QTY_T[L_].format(s=lab))} <code>{e(q["state"])}</code></p>'


def _result(lang, res):
    X_ = EV.CXT["fr" if lang == "fr" else "en"]; rows = []
    for f in ("entity", "currency", "measure", "period", "payment_bucket"):
        fr_ = res["fields"].get(f) or {}
        rows.append([e(X_[f]), f'<span data-ctx-field="{e(f)}" data-ctx-state="{e(fr_.get("state"))}">{e(X_.get(fr_.get("state"), fr_.get("state")))}</span>', e(json.dumps(fr_.get("requested"), ensure_ascii=False) if fr_.get("requested") is not None else "—"), e(json.dumps(fr_.get("bound"), ensure_ascii=False) if fr_.get("bound") is not None else "—")])
    return f'<section data-check-state="{e(res["state"])}"><h3>{e(t("result", lang))}{_frtypo.colon(lang)} {e(X_.get(res["state"], res["state"]))}</h3>' + _quantity_line(lang, res.get("quantity")) + K.table(t("result", lang), [t("field", lang), t("state", lang), X_["req"], X_["bound"]], rows, numeric_from=9) + "</section>"


def v_context(desk, lang, tkr, q, csrf, flash=None):
    tid = q1(q, "tid"); st = TV.store_for(desk); rec = st.get(tid, int(q1(q, "v")) if q1(q, "v").isdecimal() else None); ver = rec["version"]; rs = R.ResearchStore(desk.root)
    iso = R.is_isolated(desk.root); base = {"company": tkr, "tid": tid, "v": ver}
    out = [f'<h1>{e(t("h", lang))}</h1><p>{e(t("lead", lang))}</p>', "" if iso else f'<p class="flash" role="status">{e(t("not_iso", lang))}</p>']
    c = E.completeness(desk, tid, ver, _contexts=False)
    cits = [(r_, d) for r_ in c["inputs"] for d in r_["citations"] if d["citation"].get("fact_id")]
    out.append(f'<h2>{e(t("cits", lang))}</h2><ul class=c>' + "".join(f'<li><a href="{e(K.href("/thesis/context", lang, base | {"fact": d["citation"]["fact_id"]}))}">{e(EV._label(r_["label"], lang))}</a> <code>{e(d["citation"]["fact_id"])}</code></li>' for r_, d in cits) + "</ul>")
    cc_id = q1(q, "cc")
    if cc_id:
        crec = rs.get(cc_id, int(q1(q, "ccrev")) if q1(q, "ccrev").isdecimal() else None); res = CX.check(desk, crec, question_version=ver)
        out.append(f'<section data-reopened="{e(crec["id"])}" data-rev="{crec["revision"]}"><h2>{e(CX.display_name(crec["name"], lang))} (v{crec["revision"]})</h2>{_result(lang, res)}'
                   + (f'<p class="flash" role="status">{e(EV.CXT["fr" if lang == "fr" else "en"]["stale"])}</p>' if res["state"] == "STALE" else "")
                   + _cell_link(desk, lang, crec)
                   + f'<p><a href="{e(K.href("/thesis/context", lang, base | {"fact": crec["body"]["citation"]["fact_id"], "revise": crec["id"]}))}">{e(t("revise", lang))}</a></p>'
                   + '<p>' + " · ".join(f'<a href="{e(K.href("/thesis/context", lang, base | {"cc": crec["id"], "ccrev": h["revision"]}))}" data-version="{h["revision"]}">v{h["revision"]}</a>' for h in rs.history(crec["id"])) + '</p>')
        out.append(request_form(desk, lang, tkr, tid, ver, crec, csrf))                     # R03-19 W03: the next source question for this cited line (served control)
        qv = CBY.question_versions_for_context(desk, crec)                    # R03-44 yf (XA-INT-TR-R): the question versions citing this line, which
        if qv:                                                                # of them cite the pinned bytes, and a link to each
            QV_ = {"en": {"h": "Question versions citing this line", "CITES_PINNED_DOCUMENT": "cites the pinned document", "CITES_OTHER_DOCUMENT": "cites another version of the document: this association does not describe it",
                          "CITES_SEVERAL_DOCUMENTS": "cites several documents for this line", "rec": "the version this association was recorded for"},
                   "fr": {"h": "Versions de question qui citent cette ligne", "CITES_PINNED_DOCUMENT": "cite le document épinglé", "CITES_OTHER_DOCUMENT": "cite une autre version du document\u00a0: cette association ne la décrit pas",
                          "CITES_SEVERAL_DOCUMENTS": "cite plusieurs documents pour cette ligne", "rec": "la version pour laquelle cette association a été enregistrée"}}["fr" if lang == "fr" else "en"]
            out.append(f'<h3>{e(QV_["h"])}</h3><ul class=c>' + "".join(f'<li data-dependent="{e(x_["tid"])}" data-dep-kind="QUESTION" data-dep-version="{x_["version"]}" data-dep-state="{e(x_["state"])}"><a href="{e(K.href("/thesis", lang, {"company": x_["entity"] or tkr, "tid": x_["tid"], "v": x_["version"]}))}">{e(x_["tid"])} v{x_["version"]}</a> — {e(QV_[x_["state"]])}' + (f' · {e(QV_["rec"])}' if x_["recorded_for"] else "") + '</li>' for x_ in qv) + "</ul>")
        deps = CX.dependents(desk, crec)
        if deps:
            out.append(f'<h3>{e(t("dependents", lang))}</h3><ul class=c>' + "".join(f'<li data-dependent="{e(x_["id"])}" data-dep-state="{e(x_["state"])}">{e(x_["id"])} v{x_["rev"]} — {e(x_["item"])}: {e(x_["state"])} {e(", ".join(x_["why"]))}</li>' for x_ in deps) + "</ul>")
        out.append(f'<details><summary>{e(t("codes", lang))}</summary><pre style="white-space:pre-wrap">{e(json.dumps({k: res.get(k) for k in ("state", "gaps", "stale", "result_digest", "entity_mapping", "field_origins")}, indent=1, ensure_ascii=False))}</pre></details></section>')
    fact = q1(q, "fact")
    if fact:
        prop = CX.propose(desk, tid, ver, fact)
        if prop["state"] != "PROPOSED":
            out.append(f'<section data-abstain="{e(prop["state"])}"><h2>{e(t("abstain", lang))}</h2><p>{e(ABST["fr" if lang == "fr" else "en"].get(prop["state"], prop["state"]))}</p>{_cand_links(desk, lang, tid, ver, fact, prop)}</section>')
        else:
            pr = prop["proposal"]; mp = prop["dei_mapping"]
            out.append(f'<section><h2><code>{e(fact)}</code></h2><p class="mut">{e(pr["locator"]["row_label"] or "")} · {e(" / ".join(pr["locator"]["headers"] or []))} · <code>{e(pr["locator"]["doc_sha256"][:16])}…</code> table {pr["locator"]["table"]}, row {pr["locator"]["row"]}, col {pr["locator"]["col"]}</p>{_fields_table(lang, pr)}')
            out.append(f'<p>{e(t("mapping", lang))}{_frtypo.colon(lang)} ' + ("; ".join(f'<span data-mapping="{e(k)}">{e(k)} = {e(v["name"])}</span>' for k, v in mp.items()) if mp else e(t("no_mapping", lang))) + "</p></section>")
            prev = None
            if q1(q, "revise"):
                prev = rs.history(q1(q, "revise"))[-1]; rq = prev["body"]["request"]
            if q1(q, "revise") and not q1(q, "go"):                       # prefill once from the version being revised; never over the user's own entries
                q = dict(q); q["use_map"] = ["1" if prev["body"].get("entity_mapping") else ""]; q.update({"en_name": [(rq.get("entity") or {}).get("name", "")], "en_scope": [(rq.get("entity") or {}).get("consolidation", "CONSOLIDATED")], "cur": [rq.get("currency", "")], "meas": [rq.get("measure", "")], "ptype": [(rq.get("period") or {}).get("type", "POINT")], "pstart": [(rq.get("period") or {}).get("start", "")], "pend": [(rq.get("period") or {}).get("end", "")], "bucket": [rq.get("payment_bucket", "")]})
            sel = lambda name, opts, cur: f'<select name="{name}">' + "".join(f'<option value="{o}"{" selected" if o == cur else ""}>{e(t(o, lang))}</option>' for o in opts) + "</select>"
            form = (f'<input type="hidden" name="lang" value="{K.esc_exact(lang)}"><input type="hidden" name="company" value="{K.esc_exact(tkr)}"><input type="hidden" name="tid" value="{K.esc_exact(tid)}"><input type="hidden" name="v" value="{ver}"><input type="hidden" name="fact" value="{K.esc_exact(fact)}"><input type="hidden" name="go" value="1">'
                    + (f'<input type="hidden" name="revise" value="{K.esc_exact(prev["id"])}">' if prev else "")
                    + f'<fieldset><legend>{e(t("req", lang))}</legend><div class="grid"><label>{e(t("entity", lang))}<input name="en_name" value="{K.esc_exact(q1(q, "en_name"))}"></label><label>{e(t("consol", lang))}{sel("en_scope", ("CONSOLIDATED", "ENTITY_SPECIFIC"), q1(q, "en_scope") or "CONSOLIDATED")}</label>'
                    + f'<label>{e(t("currency", lang))}<input name="cur" value="{K.esc_exact(q1(q, "cur"))}"></label><label>{e(t("measure", lang))}<input name="meas" value="{K.esc_exact(q1(q, "meas"))}"></label><label>{e(t("ptype", lang))}{sel("ptype", ("POINT", "DURATION"), q1(q, "ptype") or "POINT")}</label>'
                    + f'<label>{e(t("start", lang))}<input type="date" name="pstart" value="{K.esc_exact(q1(q, "pstart"))}"></label><label>{e(t("end", lang))}<input type="date" name="pend" value="{K.esc_exact(q1(q, "pend"))}"></label><label>{e(t("bucket", lang))}<input name="bucket" value="{K.esc_exact(q1(q, "bucket"))}"></label></div>'
                    + (f'<label><input type="checkbox" name="use_map" value="1"{" checked" if q1(q, "use_map") else ""}> {e(t("use_map", lang))}</label>' if mp else "") + "</fieldset>")
            out.append(f'{K.prg_open("/thesis/context", lang)}{form}<button>{e(t("check", lang))}</button> <a href="{e(K.href("/thesis/evidence", lang, base))}">{e(t("cancel", lang))}</a></form>')
            if q1(q, "go"):
                req = request_from(q); body = CX.draft(prop, req, use_source_mapping=bool(q1(q, "use_map")))
                res = CB.check(body["binding_body"], req, CX._raw(desk, prop["citation"]["sha256"]), cite_value=prop["citation"].get("value"), cite_unit=prop["citation"].get("unit"), quote=prop["citation"].get("quote"))
                out.append(_result(lang, {"state": res["state"], "fields": res["fields"], "quantity": res.get("quantity")}))     # R03-44 yf
                from v9.delta import cite_view as _civ                                    # R03-44 lead (yz YZ-OBS-01): the /project/cite bound-cell rule here too
                res = _civ._with_cell(res, body["binding_body"], CX._raw(desk, prop["citation"]["sha256"]), prop["citation"].get("value"), prop["citation"].get("unit"), prop["citation"].get("quote"))
                if _civ._sign_opposite(res):
                    out.append(_civ._cell_line(res, lang) or f'<p class="flash" role="alert" data-save-offered="0">{e(_civ.t("conflict", lang))}</p>')
                    iso = False
                if iso:
                    tok = w.digest({"draft": body, "parent": prev["revision"] if prev else None})
                    hid = f'<input type="hidden" name="v" value="{ver}">' + "".join(f'<input type="hidden" name="{k}" value="{K.esc_exact(q1(q, k))}">' for k in ("company", "tid", "fact", "en_name", "en_scope", "cur", "meas", "ptype", "pstart", "pend", "bucket", "use_map", "revise") if q1(q, k))
                    from v9.delta import rproject as P
                    projs = "".join(f'<option value="{K.esc_exact(p_["id"])}">{e(p_["name"])}</option>' for p_ in sorted(P.current(desk), key=lambda p_: p_["id"]))
                    out.append(f'<form method="post" action="{e(K.href("/thesis/context/save", lang, {}))}"><input type="hidden" name="csrf" value="{K.esc_exact(csrf)}">{hid}<input type="hidden" name="token" value="{tok}"><label>{e(t("proj", lang))}<select name="project"><option value="">—</option>{projs}</select></label><button>{e(t("save", lang))}</button></form>')
    saved = [r_ for r_ in rs.current("CITATION_CONTEXT") if r_["body"]["question"]["tid"] == tid]
    if saved:
        out.append(f'<h2>{e(t("saved", lang))}</h2><ul class=c>' + "".join(f'<li><a href="{e(K.href("/thesis/context", lang, base | {"cc": r_["id"]}))}">{e(CX.display_name(r_["name"], lang))} (v{r_["revision"]})</a></li>' for r_ in saved) + "</ul>")
    out.append(f'<p><a href="{e(K.href("/thesis/evidence", lang, base))}">{e(t("back", lang))}</a></p>')
    return K.shell(lang, t("h", lang), "thesis", "".join(out), {"tid": tid, "v": str(ver)}, tkr, flash=flash)


def _project_of(desk, tid):
    """R03-25: the project that holds this question (first by id), for links to its archived documents; None if none does."""
    from v9.delta import rproject as P
    for p_ in sorted(P.current(desk), key=lambda p_: p_["id"]):
        if any(m.get("kind") == "QUESTION" and m.get("id") == tid for m in p_["body"].get("members") or []):
            return p_["id"]
    return None


def _cell_link(desk, lang, crec) -> str:
    """R03-25: back to the exact cited cell of the archived document (the association's own locator)."""
    loc = crec["body"].get("locator") or {}; pid = crec["body"].get("project") or _project_of(desk, crec["body"]["question"]["tid"])
    if not (pid and loc.get("doc_sha256") and loc.get("table") is not None):
        return ""
    lab = "Ouvrir la cellule citée dans le document archivé" if lang == "fr" else "Open the cited cell in the archived document"
    href = K.href("/project/doc", lang, {"pid": pid, "sha": loc["doc_sha256"], "t": loc["table"], "r": loc["row"], "c": loc["col"]}) + "#cell"
    return f'<p data-cited-locator="{e(loc["doc_sha256"])}:{loc["table"]}:{loc["row"]}:{loc["col"]}"><a href="{e(href)}">{e(lab)}</a> <span class="mut"><code>{e(loc["doc_sha256"][:16])}…</code> table {loc["table"]}, row {loc["row"]}, col {loc["col"]}</span></p>'


def _cand_links(desk, lang, tid, ver, fact, prop) -> str:
    """R03-25: for an ambiguous passage, one explicit link per candidate cell (the choice is the user's; no first match)."""
    pid = _project_of(desk, tid); sha = (prop.get("citation") or {}).get("sha256")
    if not (pid and sha and prop.get("cells")):
        return ""
    lab = "Choisir explicitement cette cellule" if lang == "fr" else "Choose this exact cell"
    return "<ul class=c>" + "".join(f'<li><a data-cand="{h["table"]}:{h["row"]}:{h["col"]}" href="{e(K.href("/project/cite", lang, {"pid": pid, "sha": sha, "t": h["table"], "r": h["row"], "c": h["col"], "tid": tid, "v": ver, "fact": fact}))}">{e(lab)}: table {h["table"]}, row {h["row"]}, col {h["col"]} — {e(h.get("row_label") or "")}</a></li>' for h in prop["cells"]) + "</ul>"


SOURCE_CLASSES = ("ISSUER_FILING", "ISSUER_RELEASE", "EXCHANGE_NOTICE", "REGULATOR", "OTHER_PRIMARY")
RQ_T = {"en": {"h": "Request the next source for this cited line", "lead": "Records what source would answer this line next (a research request, not a fetch): it is added to the chosen project.",
               "entity": "Entity", "metric": "Line", "period": "Period", "cls": "Kind of source", "proj": "Project", "save": "Save the request",
               "ISSUER_FILING": "issuer filing", "ISSUER_RELEASE": "issuer release", "EXCHANGE_NOTICE": "exchange notice", "REGULATOR": "regulator", "OTHER_PRIMARY": "other primary source"},
        "fr": {"h": "Demander la prochaine source pour cette ligne citée", "lead": "Enregistre la source qui répondrait ensuite à cette ligne (une demande de recherche, pas un téléchargement) ; elle est ajoutée au projet choisi.",
               "entity": "Entité", "metric": "Ligne", "period": "Période", "cls": "Type de source", "proj": "Projet", "save": "Enregistrer la demande",
               "ISSUER_FILING": "document déposé par l’émetteur", "ISSUER_RELEASE": "communiqué de l’émetteur", "EXCHANGE_NOTICE": "avis de la bourse", "REGULATOR": "autorité de réglementation", "OTHER_PRIMARY": "autre source primaire"}}


def request_form(desk, lang, tkr, tid, ver, crec, csrf) -> str:
    """Prefilled from the saved association: issuer name, cited row label and the cited column header. Saved through POST /project/request/save."""
    from v9.delta import rproject as P
    tt = RQ_T["fr" if lang == "fr" else "en"]; loc = crec["body"].get("locator") or {}
    try:
        ent = desk.company(tkr)["name"]
    except DeltaRefusal:
        ent = tkr
    period = (loc.get("headers") or [""])[0] if isinstance(loc.get("headers"), list) else ""
    pj = crec["body"].get("project")
    projs = "".join(f'<option value="{K.esc_exact(p_["id"])}"{" selected" if p_["id"] == pj else ""}>{e(p_["name"])}</option>' for p_ in sorted(P.current(desk), key=lambda p_: p_["id"]))
    if not projs:
        return ""
    inp = lambda n, v: f'<label>{e(tt[n])}<input name="{n}" value="{K.esc_exact(v)}" maxlength="120" autocomplete="off"></label>'
    return (f'<section data-request-form="1"><h3>{e(tt["h"])}</h3><p class="mut">{e(tt["lead"])}</p><form method="post" action="{e(K.href("/project/request/save", lang, {}))}"><input type="hidden" name="csrf" value="{K.esc_exact(csrf)}">'
            f'<input type="hidden" name="question_id" value="{K.esc_exact(f"{tid}.v{ver}")}"><input type="hidden" name="thesis_id" value="{K.esc_exact(tid)}"><input type="hidden" name="context" value="{K.esc_exact(crec["id"])}">'
            + inp("entity", ent) + inp("metric", loc.get("row_label") or "") + inp("period", period)
            + f'<label>{e(tt["cls"])}<select name="source_class">' + "".join(f'<option value="{c}">{e(tt[c])}</option>' for c in SOURCE_CLASSES) + "</select></label>"
            + f'<label>{e(tt["proj"])}<select name="pid">{projs}</select></label><button>{e(tt["save"])}</button></form></section>')


def post(desk, form, lang, csrf):
    tkr = (form.get("company") or "").strip().upper(); q = {k: [v] for k, v in form.items() if k != "csrf"}
    try:
        rs = R.ResearchStore(desk.root); ver = int(form["v"]); prev = rs.history(form["revise"])[-1] if form.get("revise") else None
        prop = CX.propose(desk, form["tid"], ver, form["fact"]); body = CX.draft(prop, request_from(q), use_source_mapping=bool(form.get("use_map")))
        if w.digest({"draft": body, "parent": prev["revision"] if prev else None}) != form.get("token"):
            raise DeltaRefusal("PREVIEW_STALE", "the check changed since it was shown; nothing was saved")
        from v9.delta import cite_view as _civ                                            # R03-44 lead (yz YZ-OBS-01): same rule as /project/cite/save
        raw_ = CX._raw(desk, prop["citation"]["sha256"]); c_ = prop["citation"]
        res = _civ._with_cell(CB.check(body["binding_body"], request_from(q), raw_, cite_value=c_.get("value"), cite_unit=c_.get("unit"), quote=c_.get("quote")), body["binding_body"], raw_, c_.get("value"), c_.get("unit"), c_.get("quote"))
        if _civ._sign_opposite(res):
            raise DeltaRefusal("CITECTX_CONFLICT", "quantity: the cited number does not read as the bound cell (sign, scale or period); a conflicting association is not saved; nothing was saved")
        r_ = CX.save(desk, body, parent=prev, project=(form.get("project") or None) if not prev else (form.get("project") or prev["body"].get("project")))
        return ("redirect", K.href("/thesis/context", lang, {"company": tkr, "tid": form["tid"], "v": ver, "cc": r_["id"]}))
    except (DeltaRefusal, ValueError, KeyError) as exc:
        msg = EV.x("title", lang) and ((K.refusal_line(exc, lang) if isinstance(exc, DeltaRefusal) else str(exc)) if lang != "fr" else ((K.refusal_line(exc, "fr") if isinstance(exc, DeltaRefusal) else "Rien n’a été enregistré\u00a0; saisie non valide — détail technique (en anglais)\u00a0: " + str(exc)) if getattr(exc, "code", "") != "NOT_AN_ISOLATED_WORKSPACE" else "Ce bureau n’est pas une copie isolée\u00a0: rien n’a été enregistré."))
        try:
            return ("html", 409, v_context(desk, lang, tkr, q, csrf, flash=msg))
        except (DeltaRefusal, ValueError, KeyError):
            return ("html", 409, K.shell(lang, "YUCLAW", "thesis", f'<p class="flash" role="alert">{e(msg)}</p>'))

# R03-43 xl: French typography (’ and U+00A0 before ; : ! ?) of this module's French display tables; keys, codes and stored records unchanged
from v9.delta import frtypo as _frtypo  # noqa: E402
_frtypo.fr_tables(T, ABST, RQ_T)
