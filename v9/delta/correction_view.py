"""Correction proposal page (R03-11 W1): what exactly would be corrected, what stays the same, and will the original be lost?
EN/FR, no script, every value escaped. The result comes first; identifiers and diff counts sit behind technical details.
Only a marked isolated workspace offers an application form. The real desk shows the two choices and writes nothing."""
from __future__ import annotations

import json

from v9.delta import corrections as CO, desk as K, research as R, source_view as SV, thesis_view as TV
from v9.delta.contracts import DeltaRefusal

X = {"en": {"title": "Evidence correction (draft)", "q": "This record has a questionable citation. What exactly would be corrected, what stays the same, and is the original kept?",
            "banner": "Draft proposal. Viewing or downloading it changes nothing: the stored record, its warning and every link to it stay as they are.",
            "none": "No correction proposal has been prepared.", "list": "Current draft proposals", "hist": "Earlier proposals replaced by a newer draft (kept)",
            "thesis": "Record", "cutoff": "Information cutoff", "reason": "Why it was proposed", "label": "Computed result of the comparison",
            "CITATION_ONLY": "Citation only: no financial field and no engine result differs", "MATERIAL_CORRECTION": "Material correction: the meaning of a financial field changes", "INCOMPLETE_NO_RELIABLE_SOURCE": "Incomplete: no reliable replacement source, so it cannot be used as clean evidence",
            "t_rows": "Field-by-field comparison of each citation", "field": "Field", "was": "Stored citation", "prop": "Proposed citation", "amount": "Amount", "avail": "public", "ret": "retrieved",
            "same": "same value", "sameu": "same amount in a different unit", "diff": "value differs", "nov": "no value in this citation", "words": "The wording differs: both passages are shown verbatim.", "noq": "no quotation (a document list entry)",
            "src": "inspect source", "draft": "Draft link between the two passages (not accepted)", "noloc": "location unavailable", "exact": "exact passage found in the archive",
            "av_conf": "public time confirmed by the archived filing index", "av_log": "public time confirmed by the fetch log", "av_only": "public time stated only by the citing record", "av_bad": "the archived record disagrees with the cited time", "not_arch": "document not in the archive",
            "t_fin": "Effect on financial inputs and results", "nofin": "No financial input differs between the two cases.", "fin": "Financial inputs that differ", "old_v": "Stored", "new_v": "Proposed", "restate": "Same amount, stated in another unit (shown so nothing is hidden)",
            "res": "Result under the same condition", "status": "Result", "tight": "Tightest period and margin", "equal": "The results are identical. That alone does not make the two evidence sets equivalent; the comparison above is what shows it.", "uneq": "The results differ.",
            "t_ch": "The two supported choices (neither is made here)", "keep": "Keep the record with its warning", "keep_d": "Nothing changes. The original case, its citations and its hindsight warning stay exactly as they are.",
            "sep": "Add a corrected draft under a separate thesis name", "sep_d": "The original record stays. A corrected draft is added under a new name; it is a draft, not an accepted interpretation.",
            "flag": "Adding this to the existing thesis name instead is not offered: it would make this older information set the latest version of that thesis.", "refs": "What keeps pointing at the original", "nb": "notebooks", "sc": "saved scenarios", "cards": "change cards", "none_r": "none",
            "pending": "Owner choice: pending. Nothing here is an approval.", "unres": "Citations with no located replacement", "ids": "Technical details", "dl": "Download this proposal with its cases (JSON)",
            "iso": "Isolated demonstration workspace", "apply": "Add the corrected draft to this isolated workspace", "nid": "New thesis name", "applied": "Added to this isolated workspace as", "preview": "Preview token", "open_ver": "Open the comparison page", "wording": "Explanatory wording that differs"},
     "fr": {"title": "Correction de preuve (brouillon)", "q": "Ce dossier contient une citation douteuse. Que serait-il corrigé, qu'est-ce qui reste identique, et l'original est-il conservé ?",
            "banner": "Proposition en brouillon. La consulter ou la télécharger ne change rien : le dossier enregistré, son avertissement et tous les liens vers lui restent tels quels.",
            "none": "Aucune proposition de correction n'a été préparée.", "list": "Propositions actuelles", "hist": "Propositions antérieures remplacées (conservées)",
            "thesis": "Dossier", "cutoff": "Date limite d'information", "reason": "Pourquoi cette proposition", "label": "Résultat calculé de la comparaison",
            "CITATION_ONLY": "Citations seulement : aucun champ financier et aucun résultat du moteur ne diffère", "MATERIAL_CORRECTION": "Correction importante : le sens d'un champ financier change", "INCOMPLETE_NO_RELIABLE_SOURCE": "Incomplète : aucune source de remplacement fiable, elle ne peut pas servir de preuve propre",
            "t_rows": "Comparaison champ par champ de chaque citation", "field": "Champ", "was": "Citation enregistrée", "prop": "Citation proposée", "amount": "Montant", "avail": "public", "ret": "récupéré",
            "same": "même valeur", "sameu": "même montant dans une autre unité", "diff": "la valeur diffère", "nov": "pas de valeur dans cette citation", "words": "La formulation diffère : les deux passages sont affichés tels quels.", "noq": "pas de citation (entrée de la liste de documents)",
            "src": "inspecter la source", "draft": "Lien de brouillon entre les deux passages (non accepté)", "noloc": "emplacement indisponible", "exact": "passage exact trouvé dans l'archive",
            "av_conf": "heure de publication confirmée par l'index de dépôt archivé", "av_log": "heure de publication confirmée par le journal de récupération", "av_only": "heure de publication indiquée seulement par l'enregistrement qui cite", "av_bad": "l'enregistrement archivé contredit l'heure citée", "not_arch": "document absent de l'archive",
            "t_fin": "Effet sur les données financières et les résultats", "nofin": "Aucune donnée financière ne diffère entre les deux dossiers.", "fin": "Données financières qui diffèrent", "old_v": "Enregistré", "new_v": "Proposé", "restate": "Même montant, exprimé dans une autre unité (affiché pour ne rien cacher)",
            "res": "Résultat sous la même condition", "status": "Résultat", "tight": "Période la plus serrée et marge", "equal": "Les résultats sont identiques. Cela seul ne rend pas les deux ensembles de preuves équivalents ; c'est la comparaison ci-dessus qui le montre.", "uneq": "Les résultats diffèrent.",
            "t_ch": "Les deux choix possibles (aucun n'est fait ici)", "keep": "Conserver le dossier avec son avertissement", "keep_d": "Rien ne change. Le dossier original, ses citations et son avertissement restent tels quels.",
            "sep": "Ajouter un brouillon corrigé sous un nom de thèse distinct", "sep_d": "Le dossier original reste. Un brouillon corrigé est ajouté sous un nouveau nom ; c'est un brouillon, pas une interprétation acceptée.",
            "flag": "L'ajouter plutôt sous le nom de thèse existant n'est pas proposé : cet ensemble d'information plus ancien deviendrait la dernière version de cette thèse.", "refs": "Ce qui continue de pointer vers l'original", "nb": "carnets", "sc": "scénarios enregistrés", "cards": "fiches de changement", "none_r": "aucun",
            "pending": "Choix du propriétaire : en attente. Rien ici n'est une approbation.", "unres": "Citations sans remplacement localisé", "ids": "Détails techniques", "dl": "Télécharger cette proposition avec ses dossiers (JSON)",
            "iso": "Espace de démonstration isolé", "apply": "Ajouter le brouillon corrigé à cet espace isolé", "nid": "Nouveau nom de thèse", "applied": "Ajouté à cet espace isolé sous le nom", "preview": "Jeton d'aperçu", "open_ver": "Ouvrir la page de comparaison", "wording": "Formulations explicatives qui diffèrent"}}


def x(k, lang):
    return X["fr" if lang == "fr" else "en"][k]


def _load_prepared(desk, doc) -> dict:
    return CO.build(desk, thesis_id=doc["thesis_id"], thesis_version=doc["thesis_version"], new_case=doc["new_case"], reason=doc["reason"], notes=doc.get("notes"), declared_label=doc.get("declared_label"))


def _pid(doc) -> str:
    return doc["_file"].rsplit(".", 1)[0]


def prepared_for(desk, tid) -> str | None:
    return next((_pid(d) for d in CO.prepared(desk) if d.get("thesis_id") == tid), None)


def resolve(desk, pid):
    """(body, new_case, record-or-None, history). A prepared file is recomputed; a saved record is read as stored."""
    for doc in CO.prepared(desk):
        if _pid(doc) == pid:
            return _load_prepared(desk, doc), doc["new_case"], None, []
    st = R.ResearchStore(desk.root); rec = st.get(pid)
    if rec["kind"] != "CORRECTION":
        raise DeltaRefusal("RESEARCH_UNKNOWN", f"{pid} is not a correction proposal")
    return rec["body"], rec["body"]["_new_case"] if "_new_case" in rec["body"] else _new_case(desk, rec), rec, st.history(pid)


def _new_case(desk, rec):
    return json.loads((desk.root / "review" / "corrections" / f"{rec['body']['new_case']['digest']}.json").read_text())


def save_record(desk, body: dict, new_case: dict, *, name="", parent=None, supersedes=None) -> dict:
    """Persist a draft proposal (and its proposed case, content-addressed, beside the store). Never touches the thesis journal."""
    from v9.delta import workspace as w
    d = desk.root / "review" / "corrections"; d.mkdir(parents=True, exist_ok=True)
    (d / f"{w.digest(new_case)}.json").write_text(json.dumps(new_case, ensure_ascii=False, sort_keys=True))
    return R.ResearchStore(desk.root).save("CORRECTION", body, name=name, parent=parent, supersedes=supersedes)


def export(desk, q) -> bytes:
    pid = q.get("id", [""])[0]; body, new_case, rec, hist = resolve(desk, pid)
    st = TV.store_for(desk); spec = st.get(body["thesis_id"], body["thesis_version"])["spec"]; old_case = st.case(spec["case"]["digest"])
    rec_ = rec or {"id": pid, "revision": 1, "parent_revision": None, "supersedes": None, "created_at": None, "record_digest": None, "name": pid, "body": body}
    return (json.dumps(CO.export_blob(desk, rec_, hist or [rec_], old_case, new_case, spec), indent=1, ensure_ascii=False, sort_keys=True, default=str) + "\n").encode("utf-8")


def apply_post(desk, form) -> dict:
    R.require_isolated(desk.root, "applying a correction proposal")
    body, new_case, _rec, _h = resolve(desk, form.get("id", ""))
    return CO.apply_separate_thesis(desk, body, new_case, new_thesis_id=(form.get("nid") or "").strip(), token=form.get("token", ""))


def _cite(desk, c, arch, lang):
    e = K.esc
    if not c or not c.get("url"):
        return f'<em>{e(x("noloc", lang))}</em>'
    href = SV.link_for(lang, c); name = c.get("title") or c["url"].rsplit("/", 1)[-1]
    a_state = {"CONFIRMED_BY_ARCHIVED_FILING_INDEX": "av_conf", "CONFIRMED_BY_FETCH_LOG": "av_log", "STATED_BY_CITING_RECORD_ONLY": "av_only", "ARCHIVED_RECORD_DISAGREES": "av_bad"}.get(arch.get("availability"))
    bits = [f'<a href="{e(href)}">{e(name)}</a>', f'{e(x("avail", lang))} {e(str(c.get("available_at"))[:19])}']
    if c.get("retrieved_at"):
        bits.append(f'{e(x("ret", lang))} {e(str(c["retrieved_at"])[:19])}')
    if arch.get("status") == "SOURCE_NOT_ARCHIVED":
        bits.append(f'<strong>{e(x("not_arch", lang))}</strong>')
    if a_state:
        bits.append(e(x(a_state, lang)))
    if arch.get("passage") in ("EXACT", "EXACT_SELECTED"):
        bits.append(e(x("exact", lang)))
    elif arch.get("passage") == "LOCATION_UNAVAILABLE":
        bits.append(f'<strong>{e(x("noloc", lang))}</strong>')
    q_ = f'<blockquote lang="en">“{e(c["quote"])}”</blockquote>' if c.get("quote") else f'<span class="mut">{e(x("noq", lang))}</span>'
    return q_ + '<br>'.join(f'<small>{b}</small>' for b in bits)


def _amount(r, lang):
    return x({"SAME_VALUE": "same", "SAME_AMOUNT_DIFFERENT_UNIT": "sameu", "VALUE_DIFFERS": "diff", "NO_VALUE_FIELD": "nov"}[r["value_comparison"]], lang)


def v_correction(desk, lang, q, csrf=None) -> bytes:
    e = K.esc; pid = (q.get("id", [""])[0] or "").strip()
    if not pid:
        return _list(desk, lang, q)
    try:
        body, new_case, rec, hist = resolve(desk, pid)
    except DeltaRefusal as exc:
        return K.refused(K.shell(lang, x("title", lang), "desk", f'{K.refusal_html(exc, lang)}', {"id": pid}, None), exc)
    cl = body["classification"]; iso = R.is_isolated(desk.root)
    o = [f'<p class="banner">{e(x("q", lang))}</p>', f'<p class="flash" role="status">{e(x("banner", lang))}</p>']
    if iso:
        o.append(f'<p class="flash" role="status"><strong>{e(x("iso", lang))}</strong></p>')
    if q.get("applied", [""])[0]:
        o.append(f'<p class="flash" role="status">{e(x("applied", lang))} {e(q["applied"][0])}</p>')
    o.append(f'<h2>{e(x(cl["label"], lang))}</h2><p><strong>{e(x("thesis", lang))}</strong>{_frtypo.colon(lang)} {e(body["thesis_id"])} v{e(body["thesis_version"])} · {e(body["entity"])} · <strong>{e(x("cutoff", lang))}</strong>{_frtypo.colon(lang)} {e(body["information_cutoff"])}</p>'
             f'<p><strong>{e(x("reason", lang))}</strong>{_frtypo.colon(lang)} {e(TV.tr(body["reason"], lang))}</p><p><strong>{e(x("pending", lang))}</strong></p>')
    if cl["reasons"]:
        o.append('<ul>' + "".join(f"<li>{e(TV.tr(r_, lang))}</li>" for r_ in cl["reasons"]) + '</ul>')
    if cl["unresolved_citations"]:
        o.append(f'<p class="flash" role="alert"><strong>{e(x("unres", lang))}</strong>{_frtypo.colon(lang)} {e(", ".join(cl["unresolved_citations"]))}</p>')
    rows = []
    for r_ in body["citations"]:
        interp = r_.get("draft_interpretation"); draft = ""
        if interp:
            draft = f'<br><small><strong>{e(x("draft", lang))}</strong>{_frtypo.colon(lang)} {e(K.L(interp, lang))}</small>'
        words = f'<br><small>{e(x("words", lang))}</small>' if r_["wording"] == "DIFFERENT_WORDS_SHOWN_BOTH" else ""
        rows.append([e(r_["path"]), _cite(desk, r_["old"], r_["old_archive"], lang), _cite(desk, r_["proposed"], r_["proposed_archive"], lang) + draft, e(_amount(r_, lang)) + words])
    o.append(K.table(x("t_rows", lang), [x("field", lang), x("was", lang), x("prop", lang), x("amount", lang)], rows, numeric_from=9))
    o.append(f'<h3>{e(x("t_fin", lang))}</h3>')
    if body["financial_changes"]:
        o.append(K.table(x("fin", lang), [x("field", lang), x("old_v", lang), x("new_v", lang)], [[e(f["path"]), e(f["old"]), e(f["new"])] for f in body["financial_changes"]], numeric_from=1))
    else:
        o.append(f'<p>{e(x("nofin", lang))}</p>')
    if body.get("restated_representation"):
        o.append(K.table(x("restate", lang), [x("field", lang), x("old_v", lang), x("new_v", lang)], [[e(f["path"]), e(f["old"]), e(f["new"])] for f in body["restated_representation"]], numeric_from=9))
    ro, rn = body["results"]["old"], body["results"]["new"]
    if ro and "status" in (rn or {}):
        o.append(K.table(x("res", lang), ["", x("old_v", lang), x("new_v", lang)], [[e(x("status", lang)), e(TV.x(ro["status"], lang)), e(TV.x(rn["status"], lang))],
                                                                                     [e(x("tight", lang)), e(f'{ro["binding_period"]}{_frtypo.colon(lang)} {TV._n(ro["binding_margin"], lang)}'), e(f'{rn["binding_period"]}{_frtypo.colon(lang)} {TV._n(rn["binding_margin"], lang)}')]], numeric_from=9))
        o.append(f'<p class="mut">{e(x("equal", lang) if ro == rn else x("uneq", lang))}</p>')
    if body.get("wording_changes"):
        o.append(f'<details><summary>{e(x("wording", lang))} ({len(body["wording_changes"])})</summary><ul>' + "".join(f'<li>{e(c["path"])}</li>' for c in body["wording_changes"]) + "</ul></details>")
    refs = CO.references_to(desk, body["thesis_id"], body["thesis_version"])
    ref_txt = ", ".join(f'{x(k, lang)}{_frtypo.colon(lang)} {", ".join(refs[f]) or x("none_r", lang)}' for k, f in (("nb", "notebooks"), ("sc", "scenarios"), ("cards", "change_cards")))   # R03-52 xj (R0352-XJ-FRTXT-01)
    o.append(f'<h3>{e(x("t_ch", lang))}</h3><ol><li><strong>{e(x("keep", lang))}</strong>. {e(x("keep_d", lang))}</li><li><strong>{e(x("sep", lang))}</strong>. {e(x("sep_d", lang))}</li></ol>')
    if body["append_flag"]["would_make_older_information_latest"]:
        o.append(f'<p class="flash" role="status">{e(x("flag", lang))}</p>')
    o.append(f'<p><strong>{e(x("refs", lang))}</strong>{_frtypo.colon(lang)} {e(ref_txt)}</p>')
    if iso and csrf and body["classification"]["label"] != CO.INCOMPLETE and not q.get("applied", [""])[0]:
        nid = f'{body["thesis_id"]}-hist'; tok = CO.preview_token(body, "APPEND_SEPARATE_THESIS", nid)
        o.append(f'<form method="post" action="{e(K.href("/review/correction/apply", lang, {}))}"><input type="hidden" name="csrf" value="{K.esc_exact(csrf)}"><input type="hidden" name="id" value="{K.esc_exact(pid)}">'
                 f'<input type="hidden" name="nid" value="{K.esc_exact(nid)}"><input type="hidden" name="token" value="{K.esc_exact(tok)}"><p>{e(x("nid", lang))}{_frtypo.colon(lang)} <strong>{e(nid)}</strong></p><button>{e(x("apply", lang))}</button></form>')
    if hist and len(hist) > 1:
        o.append(f'<details><summary>{e(x("hist", lang))}</summary><ul>' + "".join(f'<li>r{h["revision"]} · {e(h.get("created_at"))} · {e(h["body"]["classification"]["label"])}</li>' for h in hist) + "</ul></details>")
    o.append(f'<details><summary>{e(x("ids", lang))}</summary><p class="mut"><code>{e(json.dumps(body["diff_counts"]))}</code><br>{e(body["proposal_digest"])}<br>{e(body["old_case"]["digest"])} → {e(body["new_case"]["digest"])}</p></details>')
    o.append(f'<p><a href="{e(K.href("/review/correction.json", lang, {"id": pid}))}">{e(x("dl", lang))}</a> · <a href="{e(K.href("/review/versions", lang, {"tid": body["thesis_id"], "a": 1, "b": 2}))}">{e(x("open_ver", lang))}</a></p>')
    return K.shell(lang, x("title", lang), "desk", "".join(o), {"id": pid}, None)


def _list(desk, lang, q):
    e = K.esc; st = R.ResearchStore(desk.root); items = [(_pid(d), d["thesis_id"], d.get("reason", "")) for d in CO.prepared(desk)] + [(r["id"], r["body"]["thesis_id"], r["body"]["reason"]) for r in st.current("CORRECTION")]
    o = [f'<p class="banner">{e(x("q", lang))}</p>', f'<p class="flash" role="status">{e(x("banner", lang))}</p>']
    if not items:
        o.append(f'<p>{e(x("none", lang))}</p>')
    else:
        o.append(f'<h2>{e(x("list", lang))}</h2><ul>' + "".join(f'<li><a href="{e(K.href("/review/correction", lang, {"id": i}))}">{e(i)}</a> — {e(t)}: {e(TV.tr(r_, lang))}</li>' for i, t, r_ in items) + "</ul>")
    sup = st.superseded("CORRECTION")
    if sup:
        o.append(f'<details><summary>{e(x("hist", lang))}</summary><ul>' + "".join(f'<li><a href="{e(K.href("/review/correction", lang, {"id": r["id"]}))}">{e(r["id"])}</a> — {e(r["body"]["thesis_id"])}</li>' for r in sup) + "</ul></details>")
    return K.shell(lang, x("title", lang), "desk", "".join(o), {}, None)

# R03-43 xl: French typography (’ and U+00A0 before ; : ! ?) of this module's French display tables; keys, codes and stored records unchanged
from v9.delta import frtypo as _frtypo  # noqa: E402
_frtypo.fr_tables(X)
