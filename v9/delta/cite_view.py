"""Propose a citation from an archived cell (V10 R03-25 section 5). Projects → a project → Sources → an archived document → a cell →
"Propose a citation from this cell" / « Proposer une citation à partir de cette cellule ».

The page reuses the existing bounded binder and typed contract: ctxbind.propose reads only the chosen cell's table, headers, own
tag and lead-in; citectx.propose_at accepts the chosen cell only when the citation pins that very document and the quantity check
reads the cited value in that very cell (several identical cells are resolved by the explicit choice, never by a first match).
Selecting a source accepts nothing: the page shows what the document states with origins and limits, the user states what the
question means, the existing check compares the two, and saving (isolated workspaces only) creates the existing draft
CITATION_CONTEXT association, which a funding plan can then use through its own editor. A conflicting check is not saved from
this page. Re-posting the same save returns the existing association. Nothing here reviews or accepts a fact."""
from __future__ import annotations

import json
from decimal import Decimal, InvalidOperation

from v9.delta import citectx as CX, ctxbind as CB, desk as K, evidence as E, evidence_view as EV, research as R, rproject as P, srcindex as SI, tables as TB, workspace as w
from v9.delta.contracts import DeltaRefusal

e = K.esc
T = {"en": {"h": "Propose a citation from an archived cell", "lead": "Selecting a cell accepts nothing. The page shows what the archived document states about this exact cell, where each field comes from and what it does not state. You choose which citation of your question it supports and state what the question means; the check compares the two. Saving creates a draft association (not a fact review, not an acceptance), only in an isolated workspace.",
            "doc": "Document", "cell": "Chosen cell", "loc": "Location", "rowlab": "Row label", "tbl": "table", "row": "row", "col": "column", "value": "Value as shown", "headers": "Column header", "unit": "Currency × scale", "period": "Date or period", "back_cell": "Back to this cell in the document",
            "prop": "What the document states about this cell", "field": "Field", "state": "State", "values": "Value", "origin": "Where it comes from", "limits": "Limits of this proposal", "lim_ns": "not stated by the document for this cell: {f}", "lim_alt": "several values stated, none chosen: {f}",
            "dups": "The same row label and value appear in {n} cells of this document. Only the cell you chose is used; the others are listed so you can check.", "dup1": "This value appears once in this document under this row label.",
            "cits": "Which citation of your question does this cell support?", "no_cits": "No question in this project cites this document. Add a question to the project first; a cell alone cannot create a fact.", "choose": "Show the proposal for this citation",
            "abstain": "No association can be proposed", "cands": "Cells that hold the cited value (choose one explicitly):", "use_cell": "Use this exact cell",
            "req": "What the question means (your statement)", "entity": "Entity name", "consol": "Scope", "currency": "Currency", "measure": "Measure (concept)", "ptype": "Point in time or period", "start": "Period start", "end": "Date or period end", "bucket": "Payment bucket (year)",
            "use_map": "Use the identifier-to-name mapping stated by this document", "mapping": "Entity identifier stated by the same document", "no_mapping": "The document does not state its identifier and name in one place: no mapping is proposed.",
            "check": "Preview the check", "result": "Check result", "save": "Save the association (draft)", "cancel": "Cancel (nothing is saved)", "conflict": "This statement conflicts with the document. A conflicting association is not saved from this page: correct your statement or choose another cell. Nothing was saved.",
            "cell_sign": "The chosen cell (table {t}, row {r}, column {c}) shows the cited number with the opposite sign, and no sign convention is recorded: the number is judged on that cell, not on another column of the row.",
            "cell_period": "The chosen cell (table {t}, row {r}, column {c}) is not dated with the requested period: the number is judged on that cell, not on another column of the row.",
            "cell_other": "The chosen cell (table {t}, row {r}, column {c}) shows another number or scale than the cited one: the number is judged on that cell, not on another column of the row.",
            "not_iso": "This desk is not an isolated copy: you can preview and check, but nothing can be saved here.", "saved": "Associations already saved for this cell", "open": "Open", "codes": "Technical details",
            "CONSOLIDATED": "consolidated group", "ENTITY_SPECIFIC": "one legal entity", "POINT": "point in time", "DURATION": "period", "missing_doc": "That document is not in this workspace's archive (NO_DOCUMENT); nothing was proposed and nothing was written.",
            "basis_EXPLICIT_CELL": "cell chosen explicitly; it is the only cell holding the cited value", "basis_EXPLICIT_CELL_AMONG_SEVERAL": "cell chosen explicitly among {n} cells holding the cited value"},
     "fr": {"h": "Proposer une citation à partir d'une cellule archivée", "lead": "Choisir une cellule n'accepte rien. La page montre ce que le document archivé indique pour cette cellule exacte, d'où provient chaque champ et ce qu'il n'indique pas. Vous choisissez quelle citation de votre question elle étaye et indiquez ce que vise la question ; la vérification compare les deux. L'enregistrement crée une association provisoire (ni une validation de fait, ni une acceptation), seulement dans un espace de travail isolé.",
            "doc": "Document", "cell": "Cellule choisie", "loc": "Emplacement", "rowlab": "Libellé de ligne", "tbl": "tableau", "row": "ligne", "col": "colonne", "value": "Valeur affichée", "headers": "En-tête de colonne", "unit": "Devise × échelle", "period": "Date ou période", "back_cell": "Revenir à cette cellule dans le document",
            "prop": "Ce que le document indique pour cette cellule", "field": "Champ", "state": "État", "values": "Valeur", "origin": "Provenance", "limits": "Limites de cette proposition", "lim_ns": "non indiqué par le document pour cette cellule : {f}", "lim_alt": "plusieurs valeurs indiquées, aucune choisie : {f}",
            "dups": "Le même libellé de ligne et la même valeur figurent dans {n} cellules de ce document. Seule la cellule choisie est utilisée ; les autres sont listées pour vérification.", "dup1": "Cette valeur figure une seule fois dans ce document sous ce libellé de ligne.",
            "cits": "Quelle citation de votre question cette cellule étaye-t-elle ?", "no_cits": "Aucune question de ce projet ne cite ce document. Ajoutez d'abord une question au projet ; une cellule seule ne peut pas créer un fait.", "choose": "Afficher la proposition pour cette citation",
            "abstain": "Aucune association ne peut être proposée", "cands": "Cellules qui contiennent la valeur citée (choisissez-en une explicitement) :", "use_cell": "Utiliser cette cellule exacte",
            "req": "Ce que vise la question (votre énoncé)", "entity": "Nom de l'entité", "consol": "Périmètre", "currency": "Devise", "measure": "Mesure (concept)", "ptype": "Instant ou période", "start": "Début de période", "end": "Date ou fin de période", "bucket": "Tranche d'échéance (année)",
            "use_map": "Utiliser la correspondance identifiant-nom indiquée par ce document", "mapping": "Identifiant d'entité indiqué par le même document", "no_mapping": "Le document n'indique pas son identifiant et son nom au même endroit : aucune correspondance n'est proposée.",
            "check": "Prévisualiser la vérification", "result": "Résultat de la vérification", "save": "Enregistrer l'association (provisoire)", "cancel": "Annuler (rien n'est enregistré)", "conflict": "Cet énoncé contredit le document. Une association en conflit n'est pas enregistrée depuis cette page : corrigez votre énoncé ou choisissez une autre cellule. Rien n'a été enregistré.",
            "cell_sign": "La cellule choisie (tableau {t}, ligne {r}, colonne {c}) montre le nombre cité avec le signe opposé, et aucune convention de signe n’est enregistrée : le nombre est jugé sur cette cellule, pas sur une autre colonne de la ligne.",
            "cell_period": "La cellule choisie (tableau {t}, ligne {r}, colonne {c}) n’est pas datée de la période demandée : le nombre est jugé sur cette cellule, pas sur une autre colonne de la ligne.",
            "cell_other": "La cellule choisie (tableau {t}, ligne {r}, colonne {c}) montre un autre nombre ou une autre échelle que le nombre cité : le nombre est jugé sur cette cellule, pas sur une autre colonne de la ligne.",
            "not_iso": "Ce bureau n'est pas une copie isolée : vous pouvez prévisualiser et vérifier, mais rien ne peut être enregistré ici.", "saved": "Associations déjà enregistrées pour cette cellule", "open": "Ouvrir", "codes": "Détails techniques",
            "CONSOLIDATED": "groupe consolidé", "ENTITY_SPECIFIC": "une entité juridique", "POINT": "instant", "DURATION": "période", "missing_doc": "Ce document n'est pas dans l'archive de cet espace de travail (NO_DOCUMENT) ; rien n'a été proposé ni écrit.",
            "basis_EXPLICIT_CELL": "cellule choisie explicitement ; c'est la seule qui contient la valeur citée", "basis_EXPLICIT_CELL_AMONG_SEVERAL": "cellule choisie explicitement parmi {n} cellules qui contiennent la valeur citée"}}
ABST = {"en": {"NO_DOCUMENT": "the citation's pinned document is not in this archive (or no hash is pinned); nothing is checked against another file", "AMBIGUOUS_PASSAGE": "the quoted passage matches several cells; one exact cell is required — choose one below",
               "NO_CELL": "the chosen cell does not hold the cited value; nothing is bound to another cell", "AMBIGUOUS_CITATION": "this fact id is not cited exactly once in this question version; a guessed fact id cannot be bound",
               "STALE": "this cell is in another document than the one the citation pins (a changed or derived document is not the cited source); nothing is bound"},
        "fr": {"NO_DOCUMENT": "le document épinglé de la citation n'est pas dans cette archive (ou aucune empreinte n'est épinglée) ; rien n'est vérifié contre un autre fichier", "AMBIGUOUS_PASSAGE": "le passage cité correspond à plusieurs cellules ; une cellule exacte est requise — choisissez-en une ci-dessous",
               "NO_CELL": "la cellule choisie ne contient pas la valeur citée ; rien n'est rattaché à une autre cellule", "AMBIGUOUS_CITATION": "cet identifiant de fait n'est pas cité exactement une fois dans cette version de la question ; un identifiant deviné ne peut pas être rattaché",
               "STALE": "cette cellule appartient à un autre document que celui épinglé par la citation (un document modifié ou dérivé n'est pas la source citée) ; rien n'est rattaché"}}
REQ_KEYS = ("en_name", "en_scope", "cur", "meas", "ptype", "pstart", "pend", "bucket", "use_map")



# R03-44 yz (IR44-S2-12): an ALLOW-LIST of readings of the BOUND cell under which the cited number reads as that cell's number (the value as
# shown, under the filer's tag or a recorded sign convention, a dash read as zero) or under which no scale is established either way. Any
# other reading of the bound cell (opposite sign, another number or scale, the bound column not the requested date) blocks the save.
CELL_READS_AS_CITED = ("VALUE_SHOWN", "SIGN_BY_FILER_TAG", "SIGN_BY_RECORDED_CONVENTION", "ZERO_STATED_BY_DOCUMENT", "ZERO_TAGGED_ON_CELL", "DASH_UNKNOWN", "DASH_UNKNOWN_SUM_BOUNDED")
CELL_NOT_ESTABLISHED = ("UNIT_NOT_ESTABLISHED",)


def _with_cell(res, binding, raw, cite_value, cite_unit, quote):
    """R03-44 yz (IR44-S2-12): the check result with the bound cell's own quantity reading beside it (key quantity_cell; display only, the
    check itself and its digest are unchanged)."""
    if not res or res.get("quantity") is None or raw is None or cite_value is None or not cite_unit or not quote:
        return res
    per = (res.get("request") or {}).get("period") or None
    return dict(res, quantity_cell=E.quantity_check_cell({"value": cite_value, "unit": cite_unit, "quote": quote}, raw, binding.get("locator") or {}, per))


def _sign_opposite(res) -> bool:
    """R03-44 lead (yf MC4): the cited number does not read as the cell's number: opposite sign (65 cited for a cell shown as (65), no
    convention recorded) or another scale (INCONSISTENT). Such a citation is shown with its reading and never saved as checked.
    R03-44 yz (IR44-S2-12): judged on the BOUND cell (quantity_cell, see _with_cell) through the CELL_READS_AS_CITED allow-list; the row-level
    reading is used only when the quote does not locate the bound cell's row (as before)."""
    qc = (res or {}).get("quantity_cell")
    if qc and qc.get("state") != "CELL_NOT_IN_QUOTED_ROW":
        return not (qc.get("interpretation") in CELL_READS_AS_CITED or qc.get("state") in CELL_NOT_ESTABLISHED)
    return ((res or {}).get("quantity") or {}).get("state") in ("SIGN_OPPOSITE", "INCONSISTENT")


def _cell_line(res, lang) -> str:
    """R03-44 yz: why the bound cell blocks the save (EN/FR), or ''."""
    qc = (res or {}).get("quantity_cell") or {}
    if not qc or qc.get("state") == "CELL_NOT_IN_QUOTED_ROW" or not _sign_opposite(res):
        return ""
    why = "sign" if qc.get("interpretation") == "SIGN_OPPOSITE" else ("period" if qc.get("state") == "PERIOD_NOT_FOUND" else "other")
    loc = (res.get("locator") or {})
    return f'<p data-bound-cell-reading="{K.esc(qc.get("interpretation") or qc.get("state") or "")}">' + K.esc(t("cell_" + why, lang, t=loc.get("table"), r=loc.get("row"), c=loc.get("col"))) + "</p>"

def t(k, lang, **kw):
    s = T["fr" if lang == "fr" else "en"][k]
    return s.format(**kw) if kw else s


def q1(q, k, d=""):
    v = q.get(k)
    return v[0] if isinstance(v, list) and v else (v if isinstance(v, str) else d)


def _int(q, k):
    v = q1(q, k)
    return int(v) if v.isdecimal() else None


def _cell(q):
    sha, tb, rw, cl = q1(q, "sha"), _int(q, "t"), _int(q, "r"), _int(q, "c")
    return (sha, tb, rw, cl) if len(sha) == 64 and None not in (tb, rw, cl) else None


def questions(desk, rec) -> list:
    """(tid, version) of the project's QUESTION members, in member order."""
    return [(m["id"], int(m.get("rev") or 1)) for m in rec["body"].get("members") or [] if m.get("kind") == "QUESTION"]


def citations(desk, rec) -> list:
    """Every fact-id citation of the project's questions: (tid, version, fact_id, input label, citation)."""
    out = []
    for tid, ver in questions(desk, rec):
        try:
            c = E.completeness(desk, tid, ver, _contexts=False)
        except (DeltaRefusal, KeyError, ValueError):
            continue
        for r_ in c["inputs"]:
            for d in r_["citations"]:
                if d["citation"].get("fact_id"):
                    out.append((tid, ver, d["citation"]["fact_id"], r_["label"], d["citation"]))
    return out


def TV_entity(desk, tid, ver) -> str:
    from v9.delta import thesis_view as TV
    return TV.store_for(desk).get(tid, ver)["spec"]["entity"]


def quote_only(desk, rec, sha) -> list:
    """R03-45 zg (ZG-D06): (tid, version) of the project's questions that cite document `sha` by its words only (no fact identifier)."""
    out = []
    for tid, ver in questions(desk, rec):
        try:
            c = E.completeness(desk, tid, ver, _contexts=False)
        except (DeltaRefusal, KeyError, ValueError):
            continue
        if any(d["citation"].get("sha256") == sha and not d["citation"].get("fact_id") for r_ in c["inputs"] for d in r_["citations"]) and (tid, ver) not in out:
            out.append((tid, ver))
    return out


QUOTE_ONLY = {"en": ["{q} cites this document by its words only, without a fact identifier, so no cell can be proposed for that citation. The question's evidence page shows the cited passage:",
                     "Evidence of {q}"],
              "fr": ["{q} cite ce document par ses mots seulement, sans identifiant de fait ; aucune cellule ne peut donc être proposée pour cette citation. La page des preuves de la question montre le passage cité :",
                     "Preuves de {q}"]}


def same_cells(raw: bytes, table: int, row: int, col: int) -> list:
    """Cells of this document with the same row label and the same parsed value as the chosen cell (the chosen one included)."""
    doc = TB.extract(raw); tgt = None; allc = []
    for tb in doc["tables"]:
        for r_ in tb.get("rows") or []:
            for v in r_.get("values") or []:
                if v["parsed"].get("state") != "VALUE":
                    continue
                allc.append((tb["index"], v["row"], v["col"], (r_.get("label") or "").strip().lower(), v["parsed"].get("value")))
                if (tb["index"], v["row"], v["col"]) == (table, row, col):
                    tgt = allc[-1]
    if tgt is None:
        return []
    return [{"table": a_, "row": b_, "col": c_} for a_, b_, c_, lab, val in allc if lab == tgt[3] and val == tgt[4]]


def _num(v):
    try:
        return Decimal(str(v))
    except (InvalidOperation, TypeError):
        return None


def request_from(q) -> dict:
    from v9.delta import context_view as CV
    return CV.request_from(q)


def _fields_table(lang, pr):
    X_ = EV.CXT["fr" if lang == "fr" else "en"]; rows = []
    for f in CB.FIELDS:
        fx = pr["fields"].get(f) or {}
        vals = "; ".join(EV.prop_value(f, c["value"], lang) for c in fx.get("candidates") or []) or "—"       # R03-49 lead: display names
        orgs = "; ".join(sorted({X_.get(c["origin"], c["origin"]) for c in fx.get("candidates") or []})) or X_["NOT_STATED"]
        rows.append([e(EV.prop_field(f, lang)), f'<span data-prop-field="{e(f)}" data-prop-state="{e(fx.get("state"))}">{e(EV.prop_state(fx.get("state"), lang))}</span>', e(vals), e(orgs)])
    return K.table(t("prop", lang), [t("field", lang), t("state", lang), t("values", lang), t("origin", lang)], rows, numeric_from=9)


def _limits(lang, pr):
    out = []
    for f in CB.FIELDS:
        st_ = (pr["fields"].get(f) or {}).get("state")
        if st_ == "NOT_STATED":
            out.append(t("lim_ns", lang, f=EV.prop_field(f, lang)))
        elif st_ == "ALTERNATIVES":
            out.append(t("lim_alt", lang, f=EV.prop_field(f, lang)))
    for n_ in (pr.get("structure") or {}).get("structure_notes") or []:
        out.append(f'{n_.get("label") or ""}: {n_.get("state")}')
    return f'<section data-limits="{len(out)}"><h3>{e(t("limits", lang))}</h3><ul class=c>' + "".join(f"<li>{e(x_)}</li>" for x_ in out) + "</ul></section>"


def _where(lang, d_) -> str:
    return f'{t("tbl", lang)} {d_["table"]}, {t("row", lang)} {d_["row"]}, {t("col", lang)} {d_["col"]}'


def _href(lang, pid, **p):
    return K.href("/project/cite", lang, {"pid": pid, **{k: v for k, v in p.items() if v not in (None, "")}})


def _doc_href(lang, pid, sha, tb, rw, cl):
    return K.href("/project/doc", lang, {"pid": pid, "sha": sha, "t": tb, "r": rw, "c": cl}) + "#cell"


def _assoc_key(body) -> str:
    return w.digest({k: body.get(k) for k in ("question", "citation", "locator", "request", "entity_mapping", "proposal_digest")})


def existing(desk, body) -> dict | None:
    """R03-25: the current association with exactly this question, citation, cell, statement and mapping (a repeated save returns it)."""
    if not R.is_isolated(desk.root):
        return None
    k_ = _assoc_key(body)
    for rec in R.ResearchStore(desk.root).current("CITATION_CONTEXT"):
        if _assoc_key(rec["body"]) == k_:
            return rec
    return None


def _proposal(desk, q):
    tid, ver, fact = q1(q, "tid"), _int(q, "v"), q1(q, "fact"); cell = _cell(q)
    if not (tid and ver and fact):
        return None
    if cell:
        return CX.propose_at(desk, tid, ver, fact, *cell)
    return CX.propose(desk, tid, ver, fact)


def _token(body) -> str:
    return w.digest({"draft": body, "route": "/project/cite"})


def v_cite(desk, lang, q, csrf, flash=None):
    from v9.delta import context_view as CV, project_view as PV
    rec = PV._pid(desk, q); pid = rec["id"]; iso = R.is_isolated(desk.root); cell = _cell(q); out = [f'<h1>{e(t("h", lang))}</h1><p>{e(t("lead", lang))}</p>']
    if not iso:
        out.append(f'<p class="flash" role="status">{e(t("not_iso", lang))}</p>')
    raw = None
    if q1(q, "sha"):
        op = SI.open_verified(desk.root, q1(q, "sha")) if len(q1(q, "sha")) == 64 else None
        raw = op.get("raw") if op else None
        if raw is None:
            out.append(f'<p class="flash" role="alert" data-abstain="NO_DOCUMENT">{e(t("missing_doc", lang))}</p>')
            return PV.shell(lang, t("h", lang), "".join(out) + PV._back(lang, pid), q, flash=flash)
    if cell and raw is not None:
        sha, tb, rw, cl = cell
        pr = CB.propose(raw, tb, rw, cl); loc = pr["locator"]; dup = same_cells(raw, tb, rw, cl)
        fu = (pr["fields"].get("currency") or {}); fs_ = (pr["fields"].get("scale") or {}); fdate = (pr["fields"].get("measurement_date") or {})
        unit = f'{", ".join(sorted({str(c_["value"]) for c_ in fu.get("candidates") or []})) or "—"} × {", ".join(sorted({str(c_["value"]) for c_ in fs_.get("candidates") or []})) or "—"}'
        out.append(f'<section data-cell="{e(sha)}:{tb}:{rw}:{cl}" data-cell-value="{e(pr["value"]["raw"])}"><h2>{e(t("cell", lang))}</h2>'
                   + K.table(t("cell", lang), [t("field", lang), t("values", lang)], [[e(t("doc", lang)), f'<code>{e(sha)}</code>'], [e(t("loc", lang)), e(f'{t("tbl", lang)} {tb}, {t("row", lang)} {rw}, {t("col", lang)} {cl}')],
                                                                                    [e(t("rowlab", lang)), e(loc.get("row_label") or "")], [e(t("headers", lang)), e(" / ".join(loc.get("headers") or []))], [e(t("value", lang)), f'<span data-raw-value>{e(pr["value"]["raw"])}</span>'],
                                                                                    [e(t("unit", lang)), e(unit)], [e(t("period", lang)), e(", ".join(sorted({str(c_["value"]) for c_ in fdate.get("candidates") or []})) or "—")]], numeric_from=9)
                   + f'<p><a href="{e(_doc_href(lang, pid, sha, tb, rw, cl))}">{e(t("back_cell", lang))}</a></p>'
                   + (f'<p data-dup-count="{len(dup)}">{e(t("dups", lang, n=len(dup)))}</p><ul class=c>' + "".join(f'<li>{e(_where(lang, d_))}</li>' for d_ in dup) + "</ul>" if len(dup) > 1 else f'<p data-dup-count="1">{e(t("dup1", lang))}</p>')
                   + _fields_table(lang, pr) + _limits(lang, pr) + "</section>")
        cits = [x_ for x_ in citations(desk, rec) if x_[4].get("sha256") == sha]
        fact_now = q1(q, "fact")
        qo = quote_only(desk, rec, sha) if not cits else []
        if qo:                                                                    # R03-45 zg (ZG-D06): "no question cites this document" was false here
            L_ = QUOTE_ONLY["fr" if lang == "fr" else "en"]; ql = ", ".join(f"{a} v{b}" for a, b in qo); ent = lambda tid_, v_: TV_entity(desk, tid_, v_)   # noqa: E731
            out.append(f'<p class="flash" role="status" data-quote-only-citations="{e(ql)}">{e(L_[0].format(q=ql))} '
                       + " · ".join(f'<a href="{e(K.href("/thesis/evidence", lang, {"company": ent(a, b), "tid": a, "v": b}))}">{e(L_[1].format(q=f"{a} v{b}"))}</a>' for a, b in qo) + "</p>")
        elif not cits:
            out.append(f'<p class="flash" role="status" data-no-citations="1">{e(t("no_cits", lang))}</p>')
        else:
            radios = "".join(f'<label><input type="radio" name="fact" value="{K.esc_exact(f_)}" data-tid="{e(tid_)}"{" checked" if f_ == fact_now else ""} required> {e(EV._label(lab_, lang))} — <code>{e(f_)}</code> ({e(c_.get("value"))} {e(c_.get("unit"))})</label><br>' for tid_, v_, f_, lab_, c_ in cits)
            tv = {f_: (tid_, v_) for tid_, v_, f_, _l, _c in cits}; tid0, v0 = tv.get(fact_now, (cits[0][0], cits[0][1]))
            out.append(f'<section><h2>{e(t("cits", lang))}</h2><form method="get" action="{e(K.href("/project/cite", lang, {}))}"><input type="hidden" name="lang" value="{K.esc_exact(lang)}">'
                       + "".join(f'<input type="hidden" name="{k}" value="{K.esc_exact(v)}">' for k, v in (("pid", pid), ("sha", sha), ("t", tb), ("r", rw), ("c", cl), ("tid", tid0), ("v", v0)))
                       + f'<fieldset><legend>{e(t("cits", lang))}</legend>{radios}</fieldset><button>{e(t("choose", lang))}</button></form></section>')
    prop = _proposal(desk, q) if q1(q, "fact") else None
    if prop is not None and prop["state"] != "PROPOSED":
        cands = prop.get("cells") or []
        sha_c = (prop.get("citation") or {}).get("sha256")
        links = "".join(f'<li><a data-cand="{h_["table"]}:{h_["row"]}:{h_["col"]}" href="{e(_href(lang, pid, sha=sha_c, t=h_["table"], r=h_["row"], c=h_["col"], tid=q1(q, "tid"), v=q1(q, "v"), fact=q1(q, "fact")))}">{e(t("use_cell", lang))}{_frtypo.colon(lang)} {e(t("tbl", lang))} {h_["table"]}, {e(t("row", lang))} {h_["row"]}, {e(t("col", lang))} {h_["col"]} — {e(h_.get("row_label") or "")}</a></li>' for h_ in cands) if sha_c else ""
        out.append(f'<section data-abstain="{e(prop["state"])}" role="status"><h2>{e(t("abstain", lang))}</h2><p>{e(ABST["fr" if lang == "fr" else "en"].get(prop["state"], prop["state"]))}</p>'
                   + (f'<p>{e(t("cands", lang))}</p><ul class=c>{links}</ul>' if links else "") + f'<details><summary>{e(t("codes", lang))}</summary><pre style="white-space:pre-wrap">{e(json.dumps({k: prop.get(k) for k in ("state", "why", "chosen", "stale")}, indent=1, ensure_ascii=False))}</pre></details></section>')
    elif prop is not None:
        pr = prop["proposal"]; mp = prop["dei_mapping"]; basis = prop.get("locator_basis")
        if not cell:                                                                  # one cell resolved by the quote: show it and continue from it explicitly
            loc = pr["locator"]
            out.append(f'<p><a data-unique-cell="1" href="{e(_href(lang, pid, sha=loc["doc_sha256"], t=loc["table"], r=loc["row"], c=loc["col"], tid=q1(q, "tid"), v=q1(q, "v"), fact=q1(q, "fact")))}">{e(t("use_cell", lang))}{_frtypo.colon(lang)} {e(t("tbl", lang))} {loc["table"]}, {e(t("row", lang))} {loc["row"]}, {e(t("col", lang))} {loc["col"]}</a></p>')
        else:
            out.append(f'<p data-locator-basis="{e(basis)}">{e(t("basis_" + basis, lang, n=prop.get("cells_holding_value")))}</p>')
            out.append(f'<p>{e(t("mapping", lang))}{_frtypo.colon(lang)} ' + ("; ".join(f'<span data-mapping="{e(k)}">{e(k)} = {e(v["name"])}</span>' for k, v in mp.items()) if mp else e(t("no_mapping", lang))) + "</p>")
            sel = lambda name, opts, cur: f'<select name="{name}" id="ci_{name}">' + "".join(f'<option value="{o}"{" selected" if o == cur else ""}>{e(t(o, lang))}</option>' for o in opts) + "</select>"
            lbl = lambda k_, name, inner: f'<label for="ci_{name}">{e(t(k_, lang))}</label>{inner}'
            inp = lambda k_, name, typ="text": lbl(k_, name, f'<input id="ci_{name}" name="{name}" type="{typ}" value="{K.esc_exact(q1(q, name))}">')
            hid = "".join(f'<input type="hidden" name="{k}" value="{K.esc_exact(v)}">' for k, v in (("lang", lang), ("pid", pid), ("sha", cell[0]), ("t", cell[1]), ("r", cell[2]), ("c", cell[3]), ("tid", q1(q, "tid")), ("v", q1(q, "v")), ("fact", q1(q, "fact")), ("go", "1")))
            form = (hid + f'<fieldset><legend>{e(t("req", lang))}</legend><div class="grid">' + inp("entity", "en_name") + lbl("consol", "en_scope", sel("en_scope", ("CONSOLIDATED", "ENTITY_SPECIFIC"), q1(q, "en_scope") or "CONSOLIDATED"))
                    + inp("currency", "cur") + inp("measure", "meas") + lbl("ptype", "ptype", sel("ptype", ("POINT", "DURATION"), q1(q, "ptype") or "POINT")) + inp("start", "pstart", "date") + inp("end", "pend", "date") + inp("bucket", "bucket") + "</div>"
                    + (f'<label><input type="checkbox" name="use_map" value="1"{" checked" if q1(q, "use_map") else ""}> {e(t("use_map", lang))}</label>' if mp else "") + "</fieldset>")
            out.append(f'<section><h2>{e(t("req", lang))}</h2><form method="get" action="{e(K.href("/project/cite", lang, {}))}">{form}<button>{e(t("check", lang))}</button> <a href="{e(_href(lang, pid, sha=cell[0], t=cell[1], r=cell[2], c=cell[3]))}">{e(t("cancel", lang))}</a></form></section>')
            if q1(q, "go"):
                req = request_from(q); body = CX.draft(prop, req, use_source_mapping=bool(q1(q, "use_map")))
                res = CB.check(body["binding_body"], req, raw, cite_value=prop["citation"].get("value"), cite_unit=prop["citation"].get("unit"), quote=prop["citation"].get("quote"))
                res = _with_cell(res, body["binding_body"], raw, prop["citation"].get("value"), prop["citation"].get("unit"), prop["citation"].get("quote"))   # R03-44 yz (IR44-S2-12)
                out.append(CV._result(lang, {"state": res["state"], "fields": res["fields"], "quantity": res.get("quantity")}))     # R03-44 yf: the number's reading too
                if res["state"] == "CONFLICT" or _sign_opposite(res):                 # R03-44 lead (yf MC4 probe): an opposite-sign number is never saved as checked
                    out.append(_cell_line(res, lang) + f'<p class="flash" role="alert" data-save-offered="0">{e(t("conflict", lang))}</p>')
                elif iso:
                    hidden = "".join(f'<input type="hidden" name="{k}" value="{K.esc_exact(v)}">' for k, v in (("pid", pid), ("sha", cell[0]), ("t", cell[1]), ("r", cell[2]), ("c", cell[3]), ("tid", q1(q, "tid")), ("v", q1(q, "v")), ("fact", q1(q, "fact")))) \
                        + "".join(f'<input type="hidden" name="{k}" value="{K.esc_exact(q1(q, k))}">' for k in REQ_KEYS if q1(q, k))
                    out.append(f'<form method="post" action="{e(K.href("/project/cite/save", lang, {}))}" data-save-offered="1"><input type="hidden" name="csrf" value="{K.esc_exact(csrf)}">{hidden}<input type="hidden" name="token" value="{_token(body)}"><button>{e(t("save", lang))}</button></form>')
    if cell and iso:
        sha, tb, rw, cl = cell
        saved = [r_ for r_ in R.ResearchStore(desk.root).current("CITATION_CONTEXT") if (r_["body"].get("locator") or {}).get("doc_sha256") == sha and ((r_["body"].get("locator") or {}).get("table"), (r_["body"].get("locator") or {}).get("row"), (r_["body"].get("locator") or {}).get("col")) == (tb, rw, cl)]
        if saved:
            from v9.delta import citedby as _CB, source_view as _SV

            def _li(r_):                                               # R03-51 xj (R0351-XJ-DEADLINK-01): link only to a context page that opens
                qq = r_["body"].get("question") or {}; sq = _CB.saved_question(desk, qq.get("tid"), qq.get("version"))
                if sq is None:
                    return f'<li data-saved-assoc="{e(r_["id"])}" data-question-saved="0">{e(CX.display_name(r_["name"], lang))} (v{r_["revision"]}) — {e(_SV.NOQ["fr" if lang == "fr" else "en"])}</li>'
                return f'<li data-saved-assoc="{e(r_["id"])}"><a href="{e(K.href("/thesis/context", lang, {"company": sq["entity"], "tid": qq["tid"], "v": qq["version"], "cc": r_["id"]}))}">{e(CX.display_name(r_["name"], lang))} (v{r_["revision"]})</a></li>'
            out.append(f'<section><h2>{e(t("saved", lang))}</h2><ul class=c>' + "".join(_li(r_) for r_ in saved) + "</ul></section>")
    return PV.shell(lang, t("h", lang), "".join(out) + PV._back(lang, pid), q, flash=flash)


def post(desk, form, lang, csrf):
    """POST /project/cite/save. Recomputes the proposal and the check from the request; refuses a stale preview, a conflicting check
    and a non-isolated desk; a repeated save of the same association returns the existing one (no duplicate)."""
    from v9.delta import thesis_view as TV
    q = {k: [v] for k, v in form.items() if k != "csrf"}
    try:
        cell = _cell(q)
        if not cell:
            raise DeltaRefusal("CONTEXT_LOCATOR", "choose one exact cell of an archived document; nothing was saved")
        prop = _proposal(desk, q)
        if prop is None or prop["state"] != "PROPOSED":
            raise DeltaRefusal("CITECTX_ABSTAIN", f"no association can be drafted: {(prop or {}).get('state')} — {(prop or {}).get('why')}; nothing was saved")
        req = request_from(q); body = CX.draft(prop, req, use_source_mapping=bool(form.get("use_map")))
        if _token(body) != form.get("token"):
            raise DeltaRefusal("PREVIEW_STALE", "the proposal or the check changed since it was shown; nothing was saved")
        raw_ = CX._raw(desk, cell[0])
        res = CB.check(body["binding_body"], req, raw_, cite_value=prop["citation"].get("value"), cite_unit=prop["citation"].get("unit"), quote=prop["citation"].get("quote"))
        res = _with_cell(res, body["binding_body"], raw_, prop["citation"].get("value"), prop["citation"].get("unit"), prop["citation"].get("quote"))   # R03-44 yz (IR44-S2-12)
        if res["state"] == "CONFLICT" or _sign_opposite(res):
            raise DeltaRefusal("CITECTX_CONFLICT", f"the statement conflicts with the document ({', '.join(res['conflicts'] or ['quantity: the cited number does not read as the cell (sign or scale)'])}); a conflicting association is not saved from this page; nothing was saved")
        r_ = existing(desk, body) or CX.save(desk, body, project=form.get("pid") or None, name=f'Citation context: {prop["citation"]["fact_id"]} (table {cell[1]}, row {cell[2]}, column {cell[3]})')
        tk = TV.store_for(desk).get(form["tid"])["spec"]["entity"]
        return ("redirect", K.href("/thesis/context", lang, {"company": tk, "tid": form["tid"], "v": form["v"], "cc": r_["id"]}))
    except (DeltaRefusal, ValueError, KeyError) as exc:
        code = getattr(exc, "code", "")
        if lang == "fr":
            msg = "Ce bureau n’est pas une copie isolée\u00a0: rien n’a été enregistré." if code == "NOT_AN_ISOLATED_WORKSPACE" else {"CITECTX_CONFLICT": t("conflict", "fr"), "PREVIEW_STALE": "La proposition ou la vérification a changé depuis son affichage\u00a0; rien n’a été enregistré.", "CONTEXT_LOCATOR": "Choisissez une cellule exacte d’un document archivé\u00a0; rien n’a été enregistré."}.get(code) or (K.refusal_line(exc, "fr") if isinstance(exc, DeltaRefusal) else "Rien n’a été enregistré\u00a0; saisie non valide — détail technique (en anglais)\u00a0: " + str(exc))
        else:
            msg = K.refusal_line(exc, lang) if isinstance(exc, DeltaRefusal) else str(exc)
        try:
            return ("html", 409, v_cite(desk, lang, q, csrf, flash=msg))
        except (DeltaRefusal, ValueError, KeyError):
            return ("html", 409, K.shell(lang, "YUCLAW", "projects", f'<p class="flash" role="alert">{e(msg)}</p>'))

# R03-43 xl: French typography (’ and U+00A0 before ; : ! ?) of this module's French display tables; keys, codes and stored records unchanged
from v9.delta import frtypo as _frtypo  # noqa: E402
_frtypo.fr_tables(T, ABST, QUOTE_ONLY)
