"""Review workspace page (R03-6 N4): /review (EN/FR), POST /review/action (CSRF; draft actions only), /review/packet (JSON).
First screen: what needs judgment, what research continues without the owner, what a source already settled."""
from __future__ import annotations

import json
from decimal import Decimal as D

from v9.delta import desk as K, review_ws as R, thesis_view as TV, workspace as w
from v9.delta.contracts import DeltaRefusal

THESES = ("CNQ-T2", "CIFR-T1-put", "AEM-T1")                 # AEM-T1: the workbook example (R03-9 rev2) — its open questions are review records too
X = {"en": {"title": "Review: what needs your judgment", "lead": "Only interpretation choices need you. Source research continues without you. Nothing on this page approves anything; viewing or acknowledging is not approval.",
            "INTERPRETATION": "Needs your judgment — competing supported readings", "SOURCE_RESEARCH": "Source research — continues without you", "RESOLVED_BY_SOURCE": "Settled by a source — left the research queue (not owner-approved)",
            "flips": "a supported reading flips the condition", "noflip": "no supported reading flips the condition", "swing": "modeled swing of the tightest margin", "ties": "tied with", "compound": "compound with",
            "reading": "Reading", "cond": "Condition", "gap": "First funding gap", "minm": "Lowest margin", "term": "End margin", "none": "none", "next": "Next permitted source", "resolves": "resolves when",
            "affects": "Reaches", "nb": "notebooks", "cells": "template-1 cells", "passage": "Passage", "orig": "original, English", "unit": "unit", "period": "periods", "srcdate": "source date",
            "draft": "Save as draft reading", "defer": "Defer", "reject": "Reject this reading", "drafts": "Draft actions", "draft_calc": "draft calculation only — the accepted baseline is unchanged",
            "accept_note": "Acceptance is an owner action through the existing review mechanisms; this page records drafts only.", "packet": "Download the critical-path review packet (JSON, no decisions recorded)",
            "observed": "Observed compute time {s} s for {n} theses; human review time is not measured.", "values_unknown": "candidate values unknown — not guessed", "research": "Research note",
            "HOLDS": "holds", "FAILS": "fails", "UNRESOLVED": "unresolved", "REFUSED": "refused", "resolution": "Resolution", "status": "Status", "SAVE_DRAFT": "draft reading", "DEFER": "deferred", "REJECT_READING": "reading rejected",
            "route": "Typed routing (deterministic, no model)", "SELECTED": "selected", "ABSTAINED": "abstained", "NOT_STATED": "not stated", "AMBIGUOUS": "ambiguous", "NONE_OF_THE_ABOVE": "none of the above",
            "CHOOSE_FILING_SECTION": "filing section", "CLASSIFY_EVENT_STATE": "event state", "SELECT_METRIC_SPAN": "metric span", "route_note": "A routing result is a candidate for review, never an accepted fact; no probability is attached to a deterministic rule.",
            "matter": "Review record", "version": "version", "value": "Value", "ledger": "Ledger records behind this matter", "fact": "Fact", "rec": "current record", "eff": "review status", "reviews": "reviews",
            "applies": "applies to the current record", "not_applies": "earlier record — does not apply to the current record", "none_rev": "no review recorded", "not_in_ledger": "not in the ledger",
            "catalog_ev": "catalog evidence (not a ledger fact)", "owner_route": "Owner decision (existing route)", "owner_route_note": "The fact-review route records CONFIRMED / CORRECTED / REJECTED / UNRESOLVABLE against the exact fact record. No password is used (single-user local desk): the exact payload is previewed and only a separate confirmation writes it; a role typed into a form is ignored. This workspace links to it and never exercises it.",
            "would": "would set", "recon": "Reconciliation with existing records", "all": "All matters", "open_matter": "open the review record",
            "kinds": "A fact interpretation, a case-policy choice, a workbook write approval and an evaluation label are separate; none authorizes another. Source-resolved is not owner-approved."},
     "fr": {"title": "Revue : ce qui demande votre jugement", "lead": "Seuls les choix d'interprétation vous concernent. La recherche de sources continue sans vous. Rien sur cette page n'approuve quoi que ce soit ; consulter ou prendre acte n'est pas approuver.",
            "INTERPRETATION": "Demande votre jugement — lectures concurrentes étayées", "SOURCE_RESEARCH": "Recherche de sources — continue sans vous", "RESOLVED_BY_SOURCE": "Réglé par une source — sorti de la file de recherche (non approuvé par le propriétaire)",
            "flips": "une lecture étayée renverse la condition", "noflip": "aucune lecture étayée ne renverse la condition", "swing": "écart modélisé de la marge la plus serrée", "ties": "à égalité avec", "compound": "combiné avec",
            "reading": "Lecture", "cond": "Condition", "gap": "Premier déficit de financement", "minm": "Marge la plus basse", "term": "Marge finale", "none": "aucun", "next": "Prochaine source permise", "resolves": "résolu quand",
            "affects": "Touche", "nb": "carnets", "cells": "cellules du modèle 1", "passage": "Passage", "orig": "texte original, anglais", "unit": "unité", "period": "périodes", "srcdate": "date de la source",
            "draft": "Enregistrer comme lecture provisoire", "defer": "Reporter", "reject": "Rejeter cette lecture", "drafts": "Actions provisoires", "draft_calc": "calcul provisoire seulement — la base acceptée est inchangée",
            "accept_note": "L'acceptation est une action du propriétaire par les mécanismes de revue existants ; cette page n'enregistre que des ébauches.", "packet": "Télécharger le dossier de revue du chemin critique (JSON, aucune décision enregistrée)",
            "observed": "Temps de calcul observé {s}\u00a0s pour {n}\u00a0thèses ; le temps de revue humaine n'est pas mesuré.", "values_unknown": "valeurs candidates inconnues — non devinées", "research": "Note de recherche",
            "HOLDS": "tient", "FAILS": "échoue", "UNRESOLVED": "non résolu", "REFUSED": "refusé", "resolution": "Résolution", "status": "Statut", "SAVE_DRAFT": "lecture provisoire", "DEFER": "reportée", "REJECT_READING": "lecture rejetée",
            "route": "Aiguillage typé (déterministe, sans modèle)", "SELECTED": "retenu", "ABSTAINED": "abstention", "NOT_STATED": "non indiqué", "AMBIGUOUS": "ambigu", "NONE_OF_THE_ABOVE": "aucune option",
            "CHOOSE_FILING_SECTION": "section du dépôt", "CLASSIFY_EVENT_STATE": "état d'un événement", "SELECT_METRIC_SPAN": "extrait de mesure", "route_note": "Un résultat d'aiguillage est une proposition à revoir, jamais un fait accepté ; aucune probabilité n'est attachée à une règle déterministe.",
            "matter": "Dossier de revue", "version": "version", "value": "Valeur", "ledger": "Enregistrements du registre derrière ce dossier", "fact": "Fait", "rec": "enregistrement actuel", "eff": "statut de revue", "reviews": "revues",
            "applies": "s'applique à l'enregistrement actuel", "not_applies": "enregistrement antérieur — ne s'applique pas à l'actuel", "none_rev": "aucune revue enregistrée", "not_in_ledger": "absent du registre",
            "catalog_ev": "preuve du catalogue (pas un fait du registre)", "owner_route": "Décision du propriétaire (route existante)", "owner_route_note": "La route de revue des faits enregistre CONFIRMÉ / CORRIGÉ / REJETÉ / IMPOSSIBLE À RÉSOUDRE sur l'enregistrement exact du fait. Aucun mot de passe n'est utilisé (bureau local à utilisateur unique) : la charge exacte est prévisualisée et seule une confirmation distincte l'enregistre ; un rôle saisi dans un formulaire est ignoré. Cet espace y renvoie et ne l'exerce jamais.",
            "would": "fixerait", "recon": "Rapprochement avec les enregistrements existants", "all": "Tous les dossiers", "open_matter": "ouvrir le dossier de revue",
            "kinds": "Une interprétation de fait, un choix de politique du cas, une approbation d'écriture de classeur et une étiquette d'évaluation sont distincts ; aucun n'autorise l'autre. Résolu par la source n'est pas approuvé par le propriétaire."}}



# R03-44 yj (YJ-REVIEWWS-01): the reconciliation lines of /review/workspace in the page language (review_ws keeps its English note)
RECON_NOTE_EN = "read-only reconciliation; nothing is deleted, mapped by guess or approved"
RECON_W = {"en": {"fact_reviews": "FactReview", "owner_labels": "owner labels", "legacy": "legacy batch items", "unmapped": "unmapped", "pending": "owner decision pending", "note": RECON_NOTE_EN},
           "fr": {"fact_reviews": "Revues de faits", "owner_labels": "étiquettes du propriétaire", "legacy": "éléments de lots anciens", "unmapped": "non rattachés", "pending": "décision du propriétaire en attente",
                  "note": "rapprochement en lecture seule ; rien n'est supprimé, rattaché par supposition ni approuvé"}}


def _dec(v, lang):
    """A measured decimal in the page language (French decimal comma); the value itself is not rounded or changed."""
    return str(v).replace(".", ",") if lang == "fr" and isinstance(v, (int, float, str)) and str(v).replace(".", "", 1).isdigit() else v

def x(k, lang):
    return X["fr" if lang == "fr" else "en"][k]


def matter_links(desk, entity, lang, store=None) -> str:
    """Links to the review records of one issuer (used by the notebook and the change card: the same matter ids)."""
    try:
        ws = build(desk, store)
    except Exception:                                                     # noqa: BLE001 — a review build never blocks another page
        return ""
    ms = sorted({i["matter_id"] for i in ws["items"] if i.get("entity") == entity and i["group"] != "RESOLVED_BY_SOURCE"})
    return " · ".join(f'<a href="{K.esc(K.href("/review/workspace", lang, {"matter": m}))}">{K.esc(m)}</a>' for m in ms)


def _n(v, lang):
    if v is None:
        return "—"
    if TV._XD.get() or w.is_rational_str(v):                                    # R03-33: a spec/3 value is shown exactly ('p/q' with ≈)
        return TV._nx(v, lang)
    d = D(str(v)).normalize()
    return K.num(v, lang, min(3, max(0, -d.as_tuple().exponent)))


def _neg(v):
    """−v as a string: exact for a spec/3 value ('p/q' or a long decimal), the recorded Decimal form otherwise."""
    return w.xs(-w.q(v)) if w.is_rational_str(v) or w.full_active() else str(-D(v))


def ledger_for(desk, store=None):
    if store is not None:
        return store
    from v9.delta.store import DeltaStore
    p = desk.root.parent / "research" / "ledger"
    return DeltaStore(p, create=False) if p.is_dir() else None


def build(desk, store=None):
    ov = desk.root / "review" / "overlay.json"
    overlay = json.loads(ov.read_text())["items"] if ov.exists() else {}
    from v9.delta import canada_view as CV
    rf = desk.root / "review" / "routes.json"
    routes = json.loads(rf.read_text())["requests"] if rf.exists() else {}
    return R.workspace(desk.root, [t for t in THESES if t in TV.store_for(desk).ids()], overlay=overlay, catalog=CV.catalog(desk), routes=routes, store=ledger_for(desk, store))


def v_review(desk, lang, q, csrf=None, flash=None, store=None) -> bytes:
    e = K.esc; ws = build(desk, store); tr = lambda v: TV.tr(v, lang)
    mid = (q.get("matter", [""])[0] or "").strip()
    if mid:
        its = [i for i in ws["items"] if i.get("matter_id") == mid]
        if not its:
            return K.shell(lang, x("title", lang), "desk", f'<p class="flash">{e(mid)}: no such review record</p>', {"matter": mid}, None)
        o = [f'<p class="banner">{e(x("kinds", lang))}</p>', f'<h2>{e(x("matter", lang))} {e(mid)}</h2>']
        o += [_item(it, lang, csrf, tr) for it in its]
        from v9.delta import source_view as _SV                              # R03-10 T5: competing readings, each with its own source location
        o += [_SV.conflict_table(it, lang) for it in its]
        o.append(f'<p><a href="{e(K.href("/review/workspace", lang, {}))}">{e(x("all", lang))}</a></p>')
        return K.shell(lang, f'{x("matter", lang)} {mid}', "desk", "".join(o), {"matter": mid}, None)
    o = [f'<p class="banner">{e(x("lead", lang))}</p>', f'<p class="mut">{e(x("kinds", lang))}</p>']
    if flash:
        o.append(f'<p class="flash" role="status">{e(flash)}</p>')
    o.append("<ul>" + "".join(f'<li><a href="#g-{g}">{e(x(g, lang))}</a>{_frtypo.colon(lang)} {ws["counts"][g]}</li>' for g in R.GROUPS) + "</ul>")
    for g in R.GROUPS:
        o.append(f'<section aria-labelledby="g-{g}"><h2 id="g-{g}">{e(x(g, lang))}</h2>')
        for it in [i for i in ws["items"] if i["group"] == g]:
            o.append(_item(it, lang, csrf, tr))
        o.append("</section>")
    st_ = ledger_for(desk, store); bf = sorted((desk.root.parent / "research" / "review_queue").glob("BATCH_*.json")) if (desk.root.parent / "research" / "review_queue").is_dir() else []
    rc = R.reconcile(st_, ws, [b for b in bf if not b.name.endswith("RECOMMENDATIONS.json")])
    _c = _frtypo.colon(lang); W_ = RECON_W["fr" if lang == "fr" else "en"]                    # R03-44 yj (YJ-REVIEWWS-01): these lines were English on the French page
    o.append(f'<details><summary>{e(x("recon", lang))}</summary><ul><li>{e(W_["fact_reviews"])}{_c} {e(json.dumps(rc["fact_reviews"]) if rc["fact_reviews"] else "0")} · {e(W_["owner_labels"])}{_c} {rc["owner_labels"]}</li>'
             f'<li>{e(", ".join(rc["matters_without_ledger_facts"]) or "—")}{_c} {e(x("catalog_ev", lang))}</li>'
             f'<li>{e(W_["legacy"])}{_c} {len(rc["legacy_batch_items"])} · {e(W_["unmapped"])} {rc["legacy_unmapped"]} · {e(W_["pending"])} {rc["legacy_pending_owner_decision"]}</li></ul><p class="mut">{e(W_["note"] if rc["note"] == RECON_NOTE_EN else rc["note"])}</p></details>')
    o.append(f'<p class="mut">{e(x("accept_note", lang))}</p><p><a href="{e(K.href("/review/workspace/packet", lang, {}))}">{e(x("packet", lang))}</a></p>'
             f'<p class="mut">{e(x("observed", lang).format(s=_dec(ws["observed"]["compute_seconds"], lang), n=ws["observed"]["theses"]))}</p>')
    return K.shell(lang, x("title", lang), "desk", "".join(o), {}, None)


def _item(it, lang, csrf, tr) -> str:
    e = K.esc; o = [f'<article id="{e(it.get("matter_id", ""))}" style="border-top:1px solid var(--line);padding-top:8px"><h3>{e(tr(it["question"]))}</h3>']
    if it.get("matter_id"):
        o.append(f'<p class="mut">{e(x("matter", lang))}{_frtypo.colon(lang)} <a href="{e(K.href("/review/workspace", lang, {"matter": it["matter_id"]}))}">{e(it["matter_id"])}</a>' +
                 (f' · {e(it.get("thesis_id") or "")} v{e(it.get("thesis_version"))}' if it.get("thesis_id") else "") + "</p>")
    if it.get("thesis_id"):
        ask = "Poser une question à partir de ce dossier →" if lang == "fr" else "Ask a question from this record →"
        back_ = "/review/workspace?matter=" + str(it.get("matter_id") or "") + "&lang=" + lang
        o.append(f'<p class="noprint"><a href="{e(K.href("/question", lang, {"company": it["entity"], "back": back_}))}">{e(ask)}</a></p>')
    if it.get("group") == "INTERPRETATION" and it.get("thesis_id") and len(it.get("readings") or []) > 1:
        uid = it["matter_id"].split(":", 2)[2]
        o.append(f'<p><a href="{e(K.href("/review/compare", lang, {"tid": it["thesis_id"], "sel": R.selection_str({uid: list(range(min(len(it["readings"]), R.MAX_PER_QUESTION)))})}))}">{e(cx("title", lang))}</a></p>')
    meta = [it["entity"], tr(it.get("metric")) or ""] + ([f'{x("unit", lang)} {it["unit"]}'] if it.get("unit") else []) + ([f'{x("period", lang)} {", ".join(it["periods"])}'] if it.get("periods") else []) + \
           ([f'{x("srcdate", lang)} {it["source_date"]}'] if it.get("source_date") else [])
    o.append(f'<p class="mut">{e(" · ".join(m for m in meta if m))}' + (f' — {e(tr(it["scope"]))}' if it.get("scope") else "") + "</p>")
    led = it.get("ledger") or []
    if led:
        lrows = []
        for l in led:
            if l.get("status") == "CATALOG_EVIDENCE_NOT_A_LEDGER_FACT":
                lrows.append([e("—"), e(x("catalog_ev", lang)), "", ""]); continue
            if l.get("status") in ("NOT_IN_LEDGER", "LEDGER_NOT_AVAILABLE"):
                lrows.append([e(l["fact_id"]).replace(".", ".<wbr>").replace(":", ":<wbr>"), e(x("not_in_ledger", lang)), "", ""]); continue
            rv = "; ".join(f'{v["decision"]} ({v["role"]}) — {x("applies", lang) if v["applies_to_current_record"] else x("not_applies", lang)}' for v in l["reviews"]) or x("none_rev", lang)
            if l.get("superseded_by"):
                rv += (" · remplacé par " if lang == "fr" else " · superseded by ") + ", ".join(l["superseded_by"])
            lrows.append([e(l["fact_id"]).replace(".", ".<wbr>").replace(":", ":<wbr>"), e(f'{_n(l["value"], lang) if l.get("value") is not None else "—"} {l["unit"]} · {l["period"]}'), e(f'{l["effective_status"]} · {x("rec", lang)} {l["record_id"][:12]}'), e(rv)])
        o.append(K.table(x("ledger", lang), [x("fact", lang), x("value", lang), x("eff", lang), x("reviews", lang)], lrows, numeric_from=9))
        if it["group"] != "RESOLVED_BY_SOURCE" and any(l.get("record_id") for l in led):
            o.append(f'<p class="mut"><strong>{e(x("owner_route", lang))}</strong>{_frtypo.colon(lang)} <a href="{e(K.href("/review/facts", lang, {"entity": it["entity"]}))}">/review/facts?entity={e(it["entity"])}</a> — {e(x("owner_route_note", lang))}</p>')
    if it["group"] == "RESOLVED_BY_SOURCE":
        r = it["resolution"]
        o.append(f'<p><strong>{e(x("resolution", lang))}</strong>{_frtypo.colon(lang)} {e(tr(r["value"]))}</p><p lang="en">“{e(r["quote"])}”' + (f' <span class="mut">({e(x("orig", lang))})</span>' if lang == "fr" else "") +
                 f' <span class="mut">{e(r.get("url") or "")} p. {e(r.get("page"))}</span></p><p class="mut">{e(x("status", lang))}{_frtypo.colon(lang)} {e(it["status"])}</p></article>')
        return "".join(o)
    flip = x("flips", lang) if it["flips_condition"] else x("noflip", lang)
    cons = f'{flip}; {x("swing", lang)} {_n(it.get("modeled_swing"), lang)}' + (f'; {x("ties", lang)} {", ".join(it["tied_with"])}' if it.get("tied_with") else "") + (f'; {x("compound", lang)} {", ".join(it["compound"])}' if it.get("compound") else "")
    o.append(f'<p class="{"chg" if it["flips_condition"] else ""}">{e(cons)}</p>')
    if it["readings"]:
        ws_ = lambda r: "; ".join(f'{w_["path"]} {w_["from"]} → {w_["to"]}' for w_ in r.get("would_set") or [] if str(w_["from"]) != str(w_["to"])) or "—"
        rows = [[e(tr(r["label"])), e(x(r["status"], lang)), e(f'{r["first_gap"]["id"]} ({_n(r["first_gap"]["margin"], lang)})' if r.get("first_gap") else x("none", lang)), e(_n(r.get("min_margin"), lang)), e(_n(r.get("terminal"), lang)), e(ws_(r))] for r in it["readings"]]
        o.append(K.table(f'{it["item_id"]} ({it["unit"]})', [x("reading", lang), x("cond", lang), x("gap", lang), x("minm", lang), x("term", lang), x("would", lang)], rows, numeric_from=3))
    elif not it.get("candidate_values_known"):
        o.append(f'<p><span class="tag">{e(x("values_unknown", lang))}</span></p>')
    af = it.get("affected") or {}
    if af.get("notebooks") or af.get("template_cells"):
        o.append(f'<p class="mut">{e(x("affects", lang))}{_frtypo.colon(lang)} ' + "; ".join(p for p in ([f'{x("nb", lang)} {", ".join(af["notebooks"])}'] if af.get("notebooks") else []) + ([f'{x("cells", lang)} {", ".join(af["template_cells"])}'] if af.get("template_cells") else [])) + "</p>")
    for p in it.get("passages", [])[:3]:
        from v9.delta import source_view as _SV
        insp = (f' · <a href="{e(_SV.link_for(lang, p))}">{e(_SV.x("open", lang))}</a>' if p.get("url") else f' · <span class="tag long">{e(_SV.x("nourl", lang))}</span>')
        o.append(f'<p class="mut">{e(x("passage", lang))}{_frtypo.colon(lang)} <span lang="en">“{e(p["quote"][:400])}”</span>' + (f' ({e(x("orig", lang))})' if lang == "fr" else "") + (f' — {e(p.get("title") or p.get("url") or "")}' if (p.get("title") or p.get("url")) else "") + insp + "</p>")
    if it.get("research_note"):
        o.append(f'<p><strong>{e(x("research", lang))}</strong>{_frtypo.colon(lang)} {e(tr(it["research_note"]))}</p>')
    if it.get("next_source"):
        o.append(f'<p>{e(x("next", lang))}{_frtypo.colon(lang)} {e(tr(it["next_source"]))}' + (f' · {e(x("resolves", lang))}{_frtypo.colon(lang)} {e(tr(it["resolves_when"]))}' if it.get("resolves_when") else "") + "</p>")
    for rr in it.get("routing", []):
        lab = next((o["label"] for o in rr["options"] if o["id"] == rr["decision"]), None)
        dec = f'{x(rr["status"], lang) if rr["status"] in X["en"] else rr["status"]}: ' + (f'{lab}' + (f' ({_n(rr.get("value"), lang)})' if rr.get("value") else "") if lab else x(rr["decision"], lang))
        why = "; ".join(rr["why"][-2:])
        src = f' ({"source du" if lang == "fr" else "source of"} {str(rr.get("source_available_at") or "—")[:10]})'
        o.append(f'<p class="mut"><strong>{e(x("route", lang))}</strong>{e(src)} — {e(x(rr["task"], lang))}: {e(dec)} — <span lang="en">{e(why)}</span></p>')
    if it.get("routing"):
        o.append(f'<p class="mut">{e(x("route_note", lang))}</p>')
    for d in it.get("drafts", []):
        calc = d.get("draft_calculation")
        o.append(f'<p class="mut">{e(x("drafts", lang))}{_frtypo.colon(lang)} {e(x(d["action"], lang))}' + (f' #{d["reading"] + 1}' if d.get("reading") is not None else "") + f' ({e(d["state"])})' +
                 (f' → {e(x(calc["status"], lang))}, {e(x("minm", lang))} {e(_n(calc.get("min_margin"), lang))} — {e(x("draft_calc", lang))}' if calc else "") + "</p>")
    if csrf and it["readings"] and it["group"] == "INTERPRETATION":
        opts = "".join(f'<option value="{r["index"]}">{e(tr(r["label"]))}</option>' for r in it["readings"])
        o.append(f'<form method="post" action="/review/workspace/action?lang={e(lang)}" class="noprint"><input type="hidden" name="csrf" value="{K.esc_exact(csrf)}"><input type="hidden" name="item" value="{K.esc_exact(it["item_id"])}">'
                 f'<label>{e(x("reading", lang))}<br><select name="reading">{opts}</select></label> <button type="submit" name="action" value="SAVE_DRAFT">{e(x("draft", lang))}</button> '
                 f'<button class="sec" type="submit" name="action" value="REJECT_READING">{e(x("reject", lang))}</button> <button class="sec" type="submit" name="action" value="DEFER">{e(x("defer", lang))}</button></form>')
    o.append("</article>")
    return "".join(o)


def action(desk, form) -> dict:
    a = form.get("action", ""); rd = form.get("reading", "")
    return R.DraftStore(desk.root / "review").act(desk.root, item_id=form.get("item", ""), action=a, reading=int(rd) if rd.isdecimal() else None, actor_label="local customer (draft)")


def packet(desk) -> bytes:
    return json.dumps(R.owner_packet(build(desk)), indent=1, ensure_ascii=False, default=str).encode("utf-8")


# ---------------------------------------------------------------- R03-9 rev2: draft comparison of recorded readings (GET; writes nothing)
CX = {"en": {"title": "Compare readings (draft)", "banner": "Draft comparison — nothing is saved or decided here. The thesis, its case, saved notebooks and every owner choice stay exactly as they are.",
             "cond": "Condition", "pick": "Readings to compare (at most 3 per question, 27 combinations)", "go": "Compare", "res": "Results under the same condition", "readings": "Readings",
             "result": "Result", "first": "First unmet payment", "low": "Lowest payment checkpoint", "end": "Period-end margin", "chg": "Inputs changed from the current assumption",
             "cur": "Current assumption of this version", "none": "none", "ev": "Evidence behind each question", "rec": "Review record", "seek": "Next source", "fixed": "Held fixed",
             "unres": "Still unresolved (no alternative recorded, or not selected)", "dl": "Download this draft comparison (JSON)", "ver": "How this version differs from earlier versions (including a changed horizon)",
             "count": "Holds in {h} of {n} tested combinations — a count of tested cases, not a probability.", "nofin": "no new financing", "abst": "No selected combination could be evaluated: the comparison abstains.",
             "short": "short by", "refused": "not evaluated", "pending": "Owner choice: blank (pending)", "packet": "Owner review packet", "casev": "case"},
      "fr": {"title": "Comparer des lectures (brouillon)", "banner": "Comparaison provisoire — rien n'est enregistré ni décidé ici. La thèse, son dossier, les carnets enregistrés et chaque choix du propriétaire restent inchangés.",
             "cond": "Condition", "pick": "Lectures à comparer (3 au plus par question, 27 combinaisons)", "go": "Comparer", "res": "Résultats sous la même condition", "readings": "Lectures",
             "result": "Résultat", "first": "Premier paiement non couvert", "low": "Point de paiement le plus bas", "end": "Marge en fin de période", "chg": "Données modifiées par rapport à l'hypothèse actuelle",
             "cur": "Hypothèse actuelle de cette version", "none": "aucune", "ev": "Preuves derrière chaque question", "rec": "Dossier de revue", "seek": "Source suivante", "fixed": "Maintenu fixe",
             "unres": "Encore non résolu (aucune alternative enregistrée, ou non sélectionné)", "dl": "Télécharger cette comparaison provisoire (JSON)", "ver": "En quoi cette version diffère des précédentes (y compris un horizon modifié)",
             "count": "Tient dans {h} des {n} combinaisons testées — un décompte de cas testés, pas une probabilité.", "nofin": "aucun nouveau financement", "abst": "Aucune combinaison choisie n'a pu être évaluée : la comparaison s'abstient.",
             "short": "manque de", "refused": "non évalué", "pending": "Choix du propriétaire : vide (en attente)", "packet": "Dossier d'examen du propriétaire", "casev": "dossier"}}


def cx(k, lang):
    return CX["fr" if lang == "fr" else "en"][k]


def _compare_inputs(desk, q):
    tid = (q.get("tid", [""])[0] or "").strip(); st = TV.store_for(desk)
    rec = st.get(tid)
    if rec is None:
        raise DeltaRefusal("DESK", "no such thesis")
    spec = rec["spec"]; case = st.case(spec["case"]["digest"])
    sel = q.get("sel", [""])[0] if q.get("sel") else ""
    if q.get("r"):                                                         # the form's checkboxes: r=U-capex:0 r=U-capex:2 …
        acc = {}
        for v in q["r"]:
            u, _, i = v.partition(":"); acc.setdefault(u, []).append(i)
        sel = ",".join(f"{u}:{'.'.join(i)}" for u, i in acc.items())
    if not sel:                                                            # default: every recorded reading of questions with ≤ 3 readings, within the cap
        acc = {}; n = 1
        for u in spec.get("unknowns", []):
            k = len(u.get("candidates", []))
            if 0 < k <= R.MAX_PER_QUESTION and n * k <= R.MAX_COMBINATIONS:
                acc[u["id"]] = list(range(k)); n *= k
        sel = R.selection_str(acc)
    return tid, rec, spec, case, R.parse_selection(sel)


def compare_result(desk, q) -> dict:
    tid, rec, spec, case, selection = _compare_inputs(desk, q)
    return R.compare(spec, case, selection, thesis_id=tid, thesis_version=rec["version"])


def compare_json(desk, q) -> bytes:
    return (json.dumps(compare_result(desk, q), indent=1, ensure_ascii=False, sort_keys=True) + "\n").encode("utf-8")


def v_compare(desk, lang, q, store=None, csrf=None) -> bytes:
    e = K.esc; tr = lambda v: TV.tr(v, lang)
    try:
        tid, rec, spec, case, selection = _compare_inputs(desk, q)
        c = R.compare(spec, case, selection, thesis_id=tid, thesis_version=rec["version"])
    except DeltaRefusal as exc:
        tid = (q.get("tid", [""])[0] or "")
        return K.refused(K.shell(lang, cx("title", lang), "desk", f'{K.refusal_html(exc, lang)}', {"tid": tid}, None), exc)
    sel = c["selection"]; unit = TV.unit_label(spec, lang); tkr = spec["entity"]
    items = {i["matter_id"]: i for i in build(desk, store)["items"] if i.get("thesis_id") == tid}
    cond = c["condition"]
    o = [f'<p class="banner">{e(cx("banner", lang))}</p>',
         f'<p><strong>{e(cx("cond", lang))}</strong>{_frtypo.colon(lang)} {e(tid)} v{c["thesis_version"]} · {e(cx("casev", lang))} v{e(c["case_version"])} · ≥ {e(TV._n(cond["threshold"], lang))} {e(unit)} {e(cond["from"])}–{e(cond["through"])} · {e(cx("nofin", lang) if c["financing_policy"] == "NO_NEW_FINANCING_INFLOWS" else c["financing_policy"])} · {e((c["information_cutoff"] or "")[:10])}</p>']
    # selection form (GET: the selection lives in the URL, so a language switch or Back keeps it)
    chosen = R.parse_selection(sel); f_ = [f'<form method="get" action="/review/compare"><input type="hidden" name="tid" value="{K.esc_exact(tid)}"><input type="hidden" name="lang" value="{K.esc_exact(lang)}"><fieldset><legend>{e(cx("pick", lang))}</legend>']
    for u in spec.get("unknowns", []):
        if not u.get("candidates"):
            continue
        f_.append(f'<p><strong>{e(tr(u.get("question")))}</strong><br>' + "".join(
            f'<label><input type="checkbox" name="r" value="{K.esc_exact(u["id"])}:{i}"{" checked" if i in chosen.get(u["id"], []) else ""}> {e(tr(cand["label"]))}</label><br>' for i, cand in enumerate(u["candidates"])) + "</p>")
    f_.append(f'</fieldset><button type="submit">{e(cx("go", lang))}</button></form>'); o.append("".join(f_))
    fmt_pt = lambda t: "—" if not t else f'{tr(t.get("label")) or t.get("id")} ({t.get("date") or ""}): {TV._n(t.get("margin"), lang)}'
    def row(lbl, r_):
        if r_["status"] == "REFUSED":
            return [e(lbl), f'{e(cx("refused", lang))}<br><span class="mut">{e(r_.get("reason", ""))}</span>', ""]
        fu = r_.get("first_unmet_payment")
        first = (f'{e(cx("first", lang))}{_frtypo.colon(lang)} {e(tr(fu.get("label")) or fu.get("id"))} ({e(fu.get("date"))}) — {e(cx("short", lang))} {e(TV._n(_neg(fu["margin"]), lang))}' if fu
                 else f'{e(cx("low", lang))}{_frtypo.colon(lang)} {e(fmt_pt(r_.get("lowest_payment_checkpoint")))}')
        chg = "; ".join(f'{x_["path"]} {TV._n(x_["from"], lang)} → {TV._n(x_["to"], lang)}' for x_ in r_["changed_inputs"]) or cx("none", lang)
        return [f'{e(lbl)}<br><span class="mut">{e(cx("chg", lang))}{_frtypo.colon(lang)} {e(chg)}</span>', f'<strong>{e(TV.x(r_["status"], lang))}</strong><br>{first}', e(fmt_pt(r_.get("terminal")))]
    rows = [row(cx("cur", lang), c["current_assumption"])] + [row(" + ".join(tr(l_) for l_ in r_["labels"]), r_) for r_ in c["rows"]]
    if csrf:                                                               # R03-10 T2: each evaluated combination can be kept as a named draft scenario
        for i, r_ in enumerate(c["rows"], start=1):
            if r_["status"] != "REFUSED":
                rows[i][0] += save_form(lang, csrf, tid, c["thesis_version"], R.selection_str({u: [ix] for u, ix in r_["point"].items()}), " + ".join(tr(l_) for l_ in r_["labels"]))
    o.append('<style>.cmp .mut{font-weight:normal}@media (max-width:640px){.cmp table,.cmp tbody,.cmp tr,.cmp th,.cmp td{display:block;width:auto}'
             '.cmp thead{display:none}.cmp caption{display:block;text-align:left}.cmp tr{border-top:1px solid var(--line);padding:6px 0}.cmp td{border:0;padding:2px 0}.cmp td:last-child::before{content:"' + cx("end", lang).replace('"', "") + ' : "}}</style>')
    o.append('<div class="cmp">' + K.table(f'{cx("res", lang)} ({unit})', [cx("readings", lang), cx("result", lang), cx("end", lang)], rows, numeric_from=9) + "</div>")
    ev = [r_ for r_ in c["rows"] if r_["status"] != "REFUSED"]
    o.append(f'<p>{e(cx("count", lang).format(h=c["count_statement"]["holds"], n=c["count_statement"]["of"]))}</p>' if ev else f'<p class="flash">{e(cx("abst", lang))}</p>')
    o.append("<ul>" + "".join(f"<li>{e(n_)}</li>" for n_ in c["notes"]["fr" if lang == "fr" else "en"]) + "</ul>")
    o.append(f'<h2>{e(cx("ev", lang))}</h2>')
    for ax in c["axes"]:
        it = items.get(ax["matter_id"]) or {}
        from v9.delta import source_view as _SV
        ps = "".join(f'<li>{e(p_.get("measure") or "")} — {e((p_.get("available_at") or "undated")[:10])}: “{e(p_.get("quote") or "")}”' + (f' <a href="{e(_SV.link_for(lang, p_))}">{e(_SV.x("open", lang))}</a>' if p_.get("url") else f' <span class="tag long">{e(_SV.x("nourl", lang))}</span>') + "</li>" for p_ in (it.get("passages") or [])[:6])
        o.append(f'<section><h3>{e(tr(ax["question_text"]))}</h3><p>{e(cx("pending", lang))} · <a href="{e(K.href("/review/workspace", lang, {"matter": ax["matter_id"]}))}">{e(cx("rec", lang))} {e(ax["matter_id"])}</a></p>'
                 f'<ul class="mut">{ps}</ul><p class="mut">{e(cx("seek", lang))}{_frtypo.colon(lang)} {e(tr(ax["source_to_seek"]) or "—")}</p></section>')
    o.append(f'<p><strong>{e(cx("fixed", lang))}</strong>{_frtypo.colon(lang)} ' + e("; ".join(f'{k} {json.dumps(v, ensure_ascii=False) if isinstance(v, dict) else v}' for k, v in c["fixed_assumptions"].items())) + "</p>")
    if c["unresolved"]:
        rec_href = lambda uid: K.href("/review/workspace", lang, {"matter": R.matter_id(tkr, uid)})
        o.append(f'<h3>{e(cx("unres", lang))}</h3><ul>' + "".join(f'<li>{e(tr(u_["question_text"]))} — <a href="{e(rec_href(u_["question"]))}">{e(cx("rec", lang))}</a></li>' for u_ in c["unresolved"]) + "</ul>")
    o.append(f'<h2>{e(sx("saved", lang))}</h2>' + saved_list(desk, lang, tid))
    o.append(f'<p><a href="{e(K.href("/review/compare.json", lang, {"tid": tid, "sel": sel}))}">{e(cx("dl", lang))}</a> · <a href="{e(K.href("/thesis", lang, {"company": tkr, "tid": tid}))}">{e(cx("ver", lang))}</a> · '
             f'<a href="{e(K.href("/review/owner-packet", lang, {}))}">{e(cx("packet", lang))}</a></p>')
    return K.shell(lang, f'{cx("title", lang)} — {tid}', "desk", "".join(o), {"tid": tid, "sel": sel}, None)


# ---------------------------------------------------------------- R03-10 T2: saved draft scenarios (EN/FR)
SX = {"en": {"save": "Save as draft scenario", "name": "Name", "note": "Note (optional, kept as text)", "saved": "Saved draft scenarios", "none": "No saved scenario for this thesis yet.",
             "title": "Draft scenario", "pinned": "Pinned to", "reopen": "Recomputed now from its own thesis version", "REPRODUCED": "same result as when saved", "NOT_REPRODUCED": "DIFFERENT from when saved — see details",
             "PARENT_MISSING": "its thesis version is not available here: nothing is substituted", "newer": "A newer thesis version (v{v}) exists. This scenario stays pinned; you can explore the newer version as a new revision.",
             "explore": "Explore on v{v} as a new revision", "revise": "Create a revised draft", "revs": "Revisions", "cmpw": "Compare with", "go": "Compare", "dl": "Download this scenario (JSON)",
             "draftnote": "Draft research — not a decision. Saving, renaming or revising changes no case, owner choice, notebook or workbook.", "created": "Saved", "status": "Result",
             "list": "All saved draft scenarios", "side": "Two draft scenarios side by side", "diffv": "Different thesis versions: each result is shown on its own version (see the version comparison)", "readings": "Readings",
             "cutoff": "Evidence cutoff", "periods": "Periods", "policy": "Financing policy", "pending": "Still unresolved", "sources": "Sources", "first": "First unmet payment", "low": "Lowest payment checkpoint", "end": "Period-end margin"},
      "fr": {"save": "Enregistrer comme scénario provisoire", "name": "Nom", "note": "Note (facultative, conservée comme texte)", "saved": "Scénarios provisoires enregistrés", "none": "Aucun scénario enregistré pour cette thèse.",
             "title": "Scénario provisoire", "pinned": "Épinglé à", "reopen": "Recalculé maintenant à partir de sa propre version de thèse", "REPRODUCED": "même résultat qu'à l'enregistrement", "NOT_REPRODUCED": "DIFFÉRENT de l'enregistrement — voir les détails",
             "PARENT_MISSING": "sa version de thèse n'est pas disponible ici : rien n'est substitué", "newer": "Une version plus récente de la thèse (v{v}) existe. Ce scénario reste épinglé ; vous pouvez explorer la nouvelle version dans une nouvelle révision.",
             "explore": "Explorer sur v{v} dans une nouvelle révision", "revise": "Créer un brouillon révisé", "revs": "Révisions", "cmpw": "Comparer avec", "go": "Comparer", "dl": "Télécharger ce scénario (JSON)",
             "draftnote": "Recherche provisoire — pas une décision. Enregistrer, renommer ou réviser ne modifie aucun dossier, choix du propriétaire, carnet ni classeur.", "created": "Enregistré", "status": "Résultat",
             "list": "Tous les scénarios provisoires", "side": "Deux scénarios provisoires côte à côte", "diffv": "Versions de thèse différentes : chaque résultat est montré sur sa propre version (voir la comparaison de versions)", "readings": "Lectures",
             "cutoff": "Date limite des preuves", "periods": "Périodes", "policy": "Politique de financement", "pending": "Encore non résolu", "sources": "Sources", "first": "Premier paiement non couvert", "low": "Point de paiement le plus bas", "end": "Marge en fin de période"}}


def sx(k, lang):
    return SX["fr" if lang == "fr" else "en"][k]


def scenario_store(desk):
    return R.ScenarioStore(desk.root / "review")


def _pt(t, lang, short=False):
    if not t:
        return "—"
    tr = lambda v: TV.tr(v, lang)
    s = f'{tr(t.get("label")) or t.get("id")} ({t.get("date") or ""}): ' if not short else f'{t.get("date") or ""}: '
    return s + (f'{cx("short", lang)} {TV._n(_neg(t["margin"]), lang)}' if t.get("holds") is False else TV._n(t.get("margin"), lang))


def save_form(lang, csrf, tid, version, sel, suggested) -> str:
    e = K.esc
    return (f'<form method="post" action="/review/scenario/save?lang={e(lang)}" class="noprint"><input type="hidden" name="csrf" value="{K.esc_exact(csrf)}"><input type="hidden" name="tid" value="{K.esc_exact(tid)}">'
            f'<input type="hidden" name="v" value="{K.esc_exact(version)}"><input type="hidden" name="sel" value="{K.esc_exact(sel)}"><label>{e(sx("name", lang))} <input name="name" maxlength="{R.MAX_NAME}" required value="{K.esc_exact(suggested[:R.MAX_NAME])}"></label> '
            f'<button type="submit" class="sec">{e(sx("save", lang))}</button></form>')


def saved_list(desk, lang, tid=None, limit=20) -> str:
    e = K.esc; rows = []
    for r in scenario_store(desk).latest(limit * 3):
        if tid and r["thesis"]["id"] != tid:
            continue
        rows.append([f'<a href="{e(K.href("/review/scenario", lang, {"id": r["scenario_id"], "rev": r["revision"]}))}">{e(r["name"])}</a>', e(r["created_at"][:10]),
                     e(f'{r["thesis"]["id"]} v{r["thesis"]["version"]} · r{r["revision"]}'), e(TV.x(r["result"]["status"], lang)), e(_pt(r["result"]["first_unmet_payment"], lang, True)),
                     e(", ".join(u["question"] for u in r["unresolved"] if u["status"].startswith("NO_SUPPORTED")) or "—")])
        if len(rows) >= limit:
            break
    if not rows:
        return f'<p class="mut">{e(sx("none", lang))}</p>'
    return K.table(sx("saved", lang), [sx("name", lang), sx("created", lang), sx("pinned", lang), sx("status", lang), sx("first", lang), sx("pending", lang)], rows, numeric_from=9)


def v_scenario(desk, lang, q, csrf=None) -> bytes:
    e = K.esc; tr = lambda v: TV.tr(v, lang); sid = q.get("id", [""])[0]; rev = q.get("rev", [None])[0]
    try:
        ro = scenario_store(desk).reopen(desk.root, sid, rev)
    except DeltaRefusal as exc:
        return K.refused(K.shell(lang, sx("title", lang), "desk", f'{K.refusal_html(exc, lang)}<p><a href="{e(K.href("/review/scenarios", lang, {}))}">{e(sx("list", lang))}</a></p>', {}, None), exc)
    r = ro["record"]; th = r["thesis"]; res = r["result"]
    o = [f'<p class="banner">{e(sx("draftnote", lang))}</p>', f'<h2>{e(r["name"])} <span class="mut">({e(r["scenario_id"])} r{r["revision"]})</span></h2>',
         f'<p><strong>{e(sx("reopen", lang))}</strong>{_frtypo.colon(lang)} {e(sx(ro["status"], lang))}</p>']
    if ro.get("newer_version"):
        o.append(f'<p class="flash" role="status">{e(sx("newer", lang).format(v=ro["newer_version"]))}</p>')
    o.append(K.table(sx("title", lang), ["", ""], [
        [e(sx("pinned", lang)), e(f'{th["id"]} v{th["version"]} · case v{th["case_version"]} · {th["entity"]} · {th["currency"]} · {th["unit"]}')],
        [e(sx("cutoff", lang)), e((r["evidence_cutoff"] or "")[:10])], [e(sx("periods", lang)), e(" · ".join(f'{p["key"]} {p["start"]}–{p["end"]}' for p in r["periods"]) or "—")],
        [e(sx("policy", lang)), e(cx("nofin", lang) if r["financing_policy"] == "NO_NEW_FINANCING_INFLOWS" else r["financing_policy"])],
        [e(sx("readings", lang)), e(" + ".join(tr(l_) for l_ in r["labels"]))], [e(sx("status", lang)), f'<strong>{e(TV.x(res["status"], lang))}</strong>'],
        [e(sx("first", lang)), e(_pt(res["first_unmet_payment"], lang))], [e(sx("low", lang)), e(_pt(res["lowest_payment_checkpoint"], lang))], [e(sx("end", lang)), e(_pt(res["terminal"], lang))],
        [e(cx("chg", lang)), e("; ".join(f'{x_["path"]} {TV._n(x_["from"], lang)} → {TV._n(x_["to"], lang)}' for x_ in r["changed_inputs"]) or cx("none", lang))],
        [e(sx("pending", lang)), e(", ".join(f'{u["question"]} ({u["status"]})' for u in r["unresolved"]) or "—")]], numeric_from=9))
    if r["note"]:
        o.append(f'<p><strong>{e(sx("note", lang))}</strong>{_frtypo.colon(lang)} {e(r["note"])}</p>')
    from v9.delta import source_view as _SV
    o.append(f'<details><summary>{e(sx("sources", lang))}</summary><ul class="mut">' + "".join(f'<li>{e(s_.get("title") or s_.get("url"))} — {e((s_.get("available_at") or "")[:10])}' + (f' · <a href="{e(_SV.href(lang, s_["url"]))}">{e(_SV.x("open", lang))}</a>' if s_.get("url") else "") + '</li>' for s_ in r["sources"]) + "</ul>"
             f'<p class="mut">computation {e(r["computation_digest"][:16])} · witness {e(r["witness"]["summary_digest"][:16])} · record {e(r["record_digest"][:16])}</p></details>')
    revs = [x for x in scenario_store(desk).records() if x["scenario_id"] == r["scenario_id"]]
    o.append(f'<h3>{e(sx("revs", lang))}</h3><ul>' + "".join(f'<li><a href="{e(K.href("/review/scenario", lang, {"id": x["scenario_id"], "rev": x["revision"]}))}">r{x["revision"]} — {e(x["name"])}</a> · {e(x["created_at"][:16])} · {e(x["thesis"]["id"])} v{x["thesis"]["version"]}</li>' for x in revs) + "</ul>")
    if csrf:
        st = TV.store_for(desk); spec = st.get(th["id"], th["version"])["spec"]
        sel_opts = "".join(f'<p><label>{e(tr(u.get("question")))}<br><select name="r">' + f'<option value="">—</option>' +
                           "".join(f'<option value="{K.esc_exact(u["id"])}:{i}"{" selected" if r["selection"].get(u["id"]) == i else ""}>{e(tr(c["label"]))}</option>' for i, c in enumerate(u["candidates"])) + "</select></label></p>"
                           for u in spec.get("unknowns", []) if u.get("candidates"))
        o.append(f'<details><summary>{e(sx("revise", lang))}</summary><form method="post" action="/review/scenario/revise?lang={e(lang)}"><input type="hidden" name="csrf" value="{K.esc_exact(csrf)}">'
                 f'<input type="hidden" name="id" value="{K.esc_exact(r["scenario_id"])}"><input type="hidden" name="from_rev" value="{r["revision"]}"><p><label>{e(sx("name", lang))} <input name="name" maxlength="{R.MAX_NAME}" value="{K.esc_exact(r["name"])}"></label></p>'
                 f'{sel_opts}<p><label>{e(sx("note", lang))}<br><textarea name="note" rows="2" cols="50" maxlength="{R.MAX_NOTE}">{K.esc_exact(r["note"])}</textarea></label></p><button type="submit">{e(sx("revise", lang))}</button></form></details>')
        if ro.get("newer_version"):
            o.append(f'<form method="post" action="/review/scenario/revise?lang={e(lang)}"><input type="hidden" name="csrf" value="{K.esc_exact(csrf)}"><input type="hidden" name="id" value="{K.esc_exact(r["scenario_id"])}">'
                     f'<input type="hidden" name="from_rev" value="{r["revision"]}"><input type="hidden" name="newer" value="{ro["newer_version"]}"><button type="submit" class="sec">{e(sx("explore", lang).format(v=ro["newer_version"]))}</button></form>')
    others = [x for x in scenario_store(desk).latest(40) if x["scenario_id"] != r["scenario_id"]]
    if others:
        o.append(f'<form method="get" action="/review/scenarios"><input type="hidden" name="lang" value="{K.esc_exact(lang)}"><input type="hidden" name="a" value="{K.esc_exact(r["scenario_id"])}@{r["revision"]}">'
                 f'<label>{e(sx("cmpw", lang))} <select name="b">' + "".join(f'<option value="{K.esc_exact(x["scenario_id"])}@{x["revision"]}">{e(x["name"])} ({e(x["thesis"]["id"])} v{x["thesis"]["version"]})</option>' for x in others) +
                 f'</select></label> <button type="submit">{e(sx("go", lang))}</button></form>')
    o.append(f'<p><a href="{e(K.href("/review/scenario.json", lang, {"id": r["scenario_id"], "rev": r["revision"]}))}">{e(sx("dl", lang))}</a> · <a href="{e(K.href("/review/compare", lang, {"tid": th["id"]}))}">{e(cx("title", lang))}</a> · '
             f'<a href="{e(K.href("/review/scenarios", lang, {}))}">{e(sx("list", lang))}</a></p>')
    return K.shell(lang, f'{sx("title", lang)} — {r["name"]}', "desk", "".join(o), {"id": r["scenario_id"], "rev": str(r["revision"])}, None)


def scenario_json(desk, q) -> bytes:
    r = scenario_store(desk).get(q.get("id", [""])[0], q.get("rev", [None])[0])
    return (json.dumps(dict(r, export_note="draft research data: carries no confirmation, approval or owner decision"), indent=1, ensure_ascii=False, sort_keys=True) + "\n").encode("utf-8")


def v_scenarios(desk, lang, q) -> bytes:
    e = K.esc; o = [f'<p class="banner">{e(sx("draftnote", lang))}</p>']
    a, b = q.get("a", [""])[0], q.get("b", [""])[0]
    if a and b:
        try:
            pa, pb = [scenario_store(desk).reopen(desk.root, *x.split("@", 1)) for x in (a, b)]
        except (DeltaRefusal, TypeError, ValueError) as exc:
            o.append(f'{K.refusal_html(exc, lang)}'); pa = pb = None
        if pa and pb:
            ra, rb = pa["record"], pb["record"]
            same = ra["thesis"]["spec_digest"] == rb["thesis"]["spec_digest"]
            o.append(f'<h2>{e(sx("side", lang))}</h2>' + ("" if same else f'<p class="flash" role="status">{e(sx("diffv", lang))}</p>'))
            row = lambda k, f_: [e(k), e(f_(ra)), e(f_(rb))]
            o.append(K.table(sx("side", lang), ["", ra["name"], rb["name"]], [
                row(sx("pinned", lang), lambda r: f'{r["thesis"]["id"]} v{r["thesis"]["version"]} (case v{r["thesis"]["case_version"]})'),
                row(sx("readings", lang), lambda r: " + ".join(TV.tr(l_, lang) for l_ in r["labels"])),
                row(sx("status", lang), lambda r: TV.x(r["result"]["status"], lang)), row(sx("first", lang), lambda r: _pt(r["result"]["first_unmet_payment"], lang)),
                row(sx("low", lang), lambda r: _pt(r["result"]["lowest_payment_checkpoint"], lang)), row(sx("end", lang), lambda r: _pt(r["result"]["terminal"], lang)),
                row(sx("reopen", lang), lambda r: sx(pa["status"] if r is ra else pb["status"], lang))], numeric_from=9))
            if not same and ra["thesis"]["id"] == rb["thesis"]["id"]:
                o.append(f'<p><a href="{e(K.href("/review/versions", lang, {"tid": ra["thesis"]["id"], "a": ra["thesis"]["version"], "b": rb["thesis"]["version"]}))}">{e("Comparer les versions" if lang == "fr" else "Compare the two versions")}</a></p>')
    o.append(f'<h2>{e(sx("list", lang))}</h2>' + saved_list(desk, lang))
    o.append(K.unit_review_html(desk, lang))                                     # R03-38 W03: saved workspace scenarios that need a unit decision
    return K.shell(lang, sx("list", lang), "desk", "".join(o), {"a": a, "b": b}, None)


def scenario_post(desk, path, form) -> dict:
    st_ = scenario_store(desk)
    if path == "/review/scenario/save":
        sel = R.parse_selection(form.get("sel", ""))
        return st_.save(desk.root, thesis_id=form.get("tid", ""), thesis_version=form.get("v", "0"), selection=sel, name=form.get("name", ""), note=form.get("note", ""))
    sel = None
    if form.get("r_list"):
        acc = {}
        for v in form["r_list"]:
            if v:
                u, _, i = v.partition(":"); acc[u] = [int(i)]
        sel = acc or None
    return st_.revise(desk.root, form.get("id", ""), from_revision=form.get("from_rev", "0"), name=form.get("name"), note=form.get("note"), selection=sel,
                      thesis_version=int(form["newer"]) if form.get("newer") else None)


# ---------------------------------------------------------------- R03-10 T3: version / assumption comparison (EN/FR; writes nothing)
VX = {"en": {"title": "What changed, and why", "q": "Did the answer change because of a new disclosure, a correction, or because the question changed?",
             "NEW_DISCLOSURE": "new disclosure (a later information cutoff)", "CORRECTION": "correction at the same information cutoff (an old disclosure read or extracted again)",
             "METHOD_EXTENSION": "method extension at the same cutoff", "ASSUMPTION_OR_POLICY": "a changed assumption or policy (same case)", "PRESENTATION_ONLY": "presentation only (no computational input differs)",
             "HORIZON_OR_CONDITION": "a changed horizon or condition — no numeric bridge on a common basis", "UNSUPPORTED": "not comparable", "info": "Information", "hind": "Hindsight check: this case cites documents that were public only AFTER its information cutoff — its stated cutoff is not honoured by these citations (values may also appear in an earlier document, but this case does not cite it)", "hind_ok": "Hindsight check: every citation in both cases was public by its cutoff",
             "SAME_CUTOFF": "same cutoff", "EARLIER_INFORMATION_SET": "earlier information set", "basis": "Common basis", "ok": "same entity, currency, unit, condition, policy, horizon and period intervals",
             "blocked": "not on a common basis", "needed": "Needed for a numeric bridge", "res": "Results", "bridge": "Bridge of the binding margin", "group": "Input group",
             "fwd": "declared order", "rev": "reverse order", "total": "Total change", "recon": "reconciles to the full difference", "ORDER_DEPENDENT": "Contributions depend on the order: neither column is a uniquely established effect.",
             "ORDER_INDEPENDENT": "Both orders give the same contribution for every group (a decomposition of this model's inputs, not a causal claim).",
             "INCOMPLETE_INVALID_INTERMEDIATE": "An intermediate mix of inputs is not valid: the bridge is incomplete (shown as it is).", "INCOMPLETE_UNGROUPED_INPUTS": "Inputs outside the declared groups changed: residual shown.",
             "NO_COMPUTATIONAL_CHANGE": "No engine input differs.", "changed": "Changed inputs", "case_in": "case", "thesis_in": "thesis assumptions", "meta": "evidence / metadata only",
             "hist": "Separately computed same-basis replay (historical)", "dl": "Download this comparison (JSON)", "open": "open", "binding": "binding margin", "first": "first unmet payment", "end": "period-end margin", "status": "status",
             "pick": "Compare versions", "go": "Compare", "invalid": "invalid mix", "residual": "unexplained residual"},
      "fr": {"title": "Ce qui a changé, et pourquoi", "q": "La réponse a-t-elle changé à cause d'une nouvelle publication, d'une correction, ou parce que la question a changé ?",
             "NEW_DISCLOSURE": "nouvelle publication (date limite d'information plus tardive)", "CORRECTION": "correction à la même date limite (une publication ancienne relue ou réextraite)",
             "METHOD_EXTENSION": "extension de méthode à la même date limite", "ASSUMPTION_OR_POLICY": "hypothèse ou politique modifiée (même dossier)", "PRESENTATION_ONLY": "présentation seulement (aucune donnée de calcul ne diffère)",
             "HORIZON_OR_CONDITION": "horizon ou condition modifié — pas de pont chiffré sur une base commune", "UNSUPPORTED": "non comparable", "info": "Information", "hind": "Contrôle de rétrospective : ce dossier cite des documents publiés seulement APRÈS sa date limite d'information — ces citations ne respectent pas la date limite annoncée (les valeurs peuvent figurer dans un document antérieur, mais ce dossier ne le cite pas)", "hind_ok": "Contrôle de rétrospective : chaque citation des deux dossiers était publique à sa date limite",
             "SAME_CUTOFF": "même date limite", "EARLIER_INFORMATION_SET": "ensemble d'information antérieur", "basis": "Base commune", "ok": "même entité, devise, unité, condition, politique, horizon et intervalles de périodes",
             "blocked": "pas sur une base commune", "needed": "Nécessaire pour un pont chiffré", "res": "Résultats", "bridge": "Pont de la marge déterminante", "group": "Groupe de données",
             "fwd": "ordre déclaré", "rev": "ordre inverse", "total": "Variation totale", "recon": "se réconcilie avec l'écart total", "ORDER_DEPENDENT": "Les contributions dépendent de l'ordre : aucune colonne n'est un effet établi de façon unique.",
             "ORDER_INDEPENDENT": "Les deux ordres donnent la même contribution pour chaque groupe (une décomposition des données de ce modèle, pas une affirmation causale).",
             "INCOMPLETE_INVALID_INTERMEDIATE": "Un mélange intermédiaire de données n'est pas valide : le pont est incomplet (montré tel quel).", "INCOMPLETE_UNGROUPED_INPUTS": "Des données hors des groupes déclarés ont changé : résidu affiché.",
             "NO_COMPUTATIONAL_CHANGE": "Aucune donnée du moteur ne diffère.", "changed": "Données modifiées", "case_in": "dossier", "thesis_in": "hypothèses de la thèse", "meta": "preuves / métadonnées seulement",
             "hist": "Rejeu historique sur base comparable calculé séparément", "dl": "Télécharger cette comparaison (JSON)", "open": "ouvrir", "binding": "marge déterminante", "first": "premier paiement non couvert", "end": "marge en fin de période", "status": "statut",
             "pick": "Comparer des versions", "go": "Comparer", "invalid": "mélange invalide", "residual": "résidu inexpliqué"}}


def vx(k, lang):
    return VX["fr" if lang == "fr" else "en"].get(k, k)


def versions_result(desk, q) -> dict:
    from v9.delta import bridge as BR
    st = TV.store_for(desk)
    if q.get("sa") and q.get("sb"):
        ss = scenario_store(desk); ra, rb = [ss.get(*q[k][0].split("@", 1)) for k in ("sa", "sb")]
        return BR.compare_scenarios(ra, rb, st)
    tid = (q.get("tid", [""])[0] or "").strip(); rec = st.get(tid)
    if rec is None:
        raise DeltaRefusal("DESK", "no such thesis")
    try:
        va = int(q.get("a", [rec["version"] - 1])[0]); vb = int(q.get("b", [rec["version"]])[0])
    except (TypeError, ValueError):
        raise DeltaRefusal("DESK", "versions must be numbers") from None
    if not (1 <= va <= rec["version"] and 1 <= vb <= rec["version"]):
        raise DeltaRefusal("DESK", f"{tid} has versions 1–{rec['version']}")
    ra_, rb_ = st.get(tid, va), st.get(tid, vb)
    sa, sb = ra_["spec"], rb_["spec"]
    return BR.compare_versions({"thesis_id": tid, "version": va}, sa, st.case(sa["case"]["digest"]), {"thesis_id": tid, "version": vb}, sb, st.case(sb["case"]["digest"]))


def versions_json(desk, q) -> bytes:
    return (json.dumps(versions_result(desk, q), indent=1, ensure_ascii=False, sort_keys=True, default=str) + "\n").encode("utf-8")


def bridge_html(br, lang, unit) -> str:
    """Forward and reverse substitution tables of one bridge (shared by real comparisons and the FICTIONAL fixture)."""
    e = K.esc; tr = lambda v: TV.tr(v, lang); gl = br["group_labels"]; rev = {s_["group"]: s_ for s_ in br["reverse"]}
    cell = lambda s_: e(TV._n(s_["contribution"], lang)) if s_["valid"] else e(vx("invalid", lang)) + f' <span class="mut">({e(s_.get("reason") or "")})</span>'
    rows = [[e(tr(gl[s_["group"]])), cell(s_), cell(rev[s_["group"]])] for s_ in br["forward"]]
    rows.append([f'<strong>{e(vx("total", lang))}</strong>', f'<strong>{e(TV._n(br["total"], lang))}</strong>', f'<strong>{e(TV._n(br["total"], lang))}</strong>'])
    o = [K.table(f'{vx("bridge", lang)} ({unit}): {TV._n(br["start"], lang)} → {TV._n(br["end"], lang)}', [vx("group", lang), vx("fwd", lang), vx("rev", lang)], rows, numeric_from=1)]
    o.append(f'<p>{e(vx(br["status"], lang))} ' + (f'{e(vx("recon", lang))}.' if br["reconciles"]["forward"] and br["reconciles"]["reverse"] else "") +
             (f' {e(vx("residual", lang))}{_frtypo.colon(lang)} {e(TV._n(br["unexplained_residual"], lang))}' if br.get("unexplained_residual") else "") + "</p>")
    o.append(f'<p class="mut">{e(" → ".join(tr(gl[g]) for g in br["order"]))}</p>')
    return "".join(o)


FIX_T = {"en": {"title": "FICTIONAL fixture — why a bridge can depend on the order", "body": "A result that multiplies two inputs: old a = 2, b = 3 → 6; new a = 4, b = 5 → 20. Substituting a first gives a +6 and b +8; substituting b first gives b +4 and a +10. Both orders reconcile to +14, so neither split is a uniquely established effect — the page shows both, never an average.",
                 "a": "input a (2 → 4)", "b": "input b (3 → 5)", "unit": "fictional units", "back": "Back to real comparisons"},
         "fr": {"title": "Exemple FICTIF — pourquoi un pont peut dépendre de l'ordre", "body": "Un résultat qui multiplie deux données : ancien a = 2, b = 3 → 6 ; nouveau a = 4, b = 5 → 20. En substituant a d'abord : a +6 et b +8 ; b d'abord : b +4 et a +10. Les deux ordres se rapprochent à +14 : aucune répartition n'est un effet établi de façon unique — la page montre les deux, jamais une moyenne.",
                 "a": "donnée a (2 → 4)", "b": "donnée b (3 → 5)", "unit": "unités fictives", "back": "Retour aux comparaisons réelles"}}


def v_fixture_interaction(lang) -> bytes:
    """R03-10 T3-B: the FICTIONAL order-dependence fixture, through the SAME bridge algorithm and table as real comparisons."""
    from v9.delta import bridge as BR
    e = K.esc; L = "fr" if lang == "fr" else "en"; ft = FIX_T[L]
    f = lambda taken: (4 if "a" in taken else 2) * (5 if "b" in taken else 3)
    br = BR.substitution_bridge(["a", "b"], f, ["a", "b"]) | {"start": "6", "end": "20", "group_labels": {"a": {"en": FIX_T["en"]["a"], "fr": FIX_T["fr"]["a"]}, "b": {"en": FIX_T["en"]["b"], "fr": FIX_T["fr"]["b"]}}}
    body = f'<p class="banner">{e(ft["title"])}</p><p>{e(ft["body"])}</p>' + bridge_html(br, lang, ft["unit"]) + f'<p><a href="{e(K.href("/review/versions", lang, {"tid": "AEM-T1", "a": "1", "b": "2"}))}">{e(ft["back"])}</a></p>'
    return K.shell(lang, ft["title"], "desk", body, {"fixture": "interaction"}, None)


def _correction_link(desk, tid, lang) -> str:
    """The prepared draft correction for this record, if one exists (read-only link; nothing is applied from here)."""
    from v9.delta import correction_view as _CV
    pid = _CV.prepared_for(desk, tid)
    if not pid:
        return ""
    txt = "Voir la correction proposée en brouillon (rien n’est appliqué)" if lang == "fr" else "See the proposed draft correction (nothing is applied)"
    return f'<p><a href="{K.esc(K.href("/review/correction", lang, {"id": pid}))}">{K.esc(txt)}</a></p>'


KEY_L = {"version": ("case version", "version du dossier"), "as_of": ("case date", "date du dossier"), "information_cutoff": ("information cutoff", "date limite d’information"),
         "revision": ("revision note", "note de révision"), "sources": ("sources", "sources"), "limitations": ("limitations", "limites"), "label": ("label", "libellé"),
         "case_digest": ("case fingerprint", "empreinte du dossier"), "notes": ("notes", "notes"), "built_by": ("built by", "construit par"), "built_at": ("built at", "construit le"),
         "method": ("method", "méthode"), "accounts": ("accounts", "comptes"), "interest": ("interest", "intérêts"), "long_obligations": ("long-dated obligations", "obligations à long terme"),
         "obligations": ("obligations", "obligations"), "periods": ("periods", "périodes"), "release_conditions": ("release conditions", "conditions de déblocage"),
         "shares": ("shares", "actions"), "window_choices": ("window choices", "choix de fenêtre"), "window_years": ("window years", "années de la fenêtre"),
         "unit": ("unit", "unité"), "entity": ("company", "société"), "currency": ("currency", "devise")}


def key_label(k, lang) -> str:
    """R03-52 xj (R0352-XJ-FRTXT-01): a changed case/thesis key named in words (the evidence page names first); unknown keys are shown as they are."""
    from v9.delta import evidence_view as _EV
    L_ = "fr" if lang == "fr" else "en"
    if k in _EV.NAMES[L_]:
        return _EV.NAMES[L_][k]
    return KEY_L[k][1 if L_ == "fr" else 0] if k in KEY_L else str(k)


def v_versions(desk, lang, q) -> bytes:
    e = K.esc; tr = lambda v: TV.tr(v, lang)
    if (q.get("fixture", [""])[0] or "") == "interaction":
        return v_fixture_interaction(lang)
    try:
        c = versions_result(desk, q)
    except DeltaRefusal as exc:
        return K.refused(K.shell(lang, vx("title", lang), "desk", f'{K.refusal_html(exc, lang)}', {}, None), exc)
    A, B_ = c["a"], c["b"]; cl = c["classification"]; comp = c["compatibility"]; tid = A["thesis_id"]
    spec_b = TV.store_for(desk).get(tid, B_["version"])["spec"]; unit = TV.unit_label(spec_b, lang)
    lab = lambda r: (f'{r.get("name")} — ' if r.get("name") else "") + f'{r["thesis_id"]} v{r["version"]} ({"dossier" if lang == "fr" else "case"} v{r["case_version"]})'
    o = [f'<p class="banner">{e(vx("q", lang))}</p>', f'<h2>{e(lab(A))} → {e(lab(B_))}</h2>',
         f'<p><strong>{e(vx(cl["kind"], lang))}</strong> · {e(vx("info", lang))}{_frtypo.colon(lang)} {e(vx(cl["information"], lang))} ({e(cl["information_cutoff"][0][:10])} → {e(cl["information_cutoff"][1][:10])})</p>']
    from v9.delta import source_view as _SV
    ca_ = c.get("cutoff_audit") or {}; bad = [(k, a_) for k, a_ in sorted(ca_.items()) if a_["status"] == "CITES_AFTER_CUTOFF"]
    if bad:
        o.append(f'<div class="flash" role="alert"><p><strong>{e(vx("hind", lang))}</strong></p><ul>' + "".join(
            f'<li>{e(lab(A if k == "a" else B_))} — {e(a_["cutoff"][:10])}{_frtypo.colon(lang)} ' + _frtypo.sep(lang).join(f'{e(v_["path"])} ({e(v_["available_at"][:10])}{", " + chr(60) + "a href=" + chr(34) + e(_SV.href(lang, v_["url"], None, v_["available_at"])) + chr(34) + chr(62) + e(_SV.x("open", lang)) + "</a>" if v_.get("url") else ""})' for v_ in a_["violations"][:8])
            + (f' … +{len(a_["violations"]) - 8}' if len(a_["violations"]) > 8 else "") + "</li>" for k, a_ in bad) + "</ul>" + _correction_link(desk, tid, lang) + "</div>")
    elif ca_:
        o.append(f'<p class="mut">{e(vx("hind_ok", lang))}</p>')
    o.append(f'<p><strong>{e(vx("basis", lang))}</strong>{_frtypo.colon(lang)} ' + (e(vx("ok", lang)) if comp["comparable"] else f'{e(vx("blocked", lang))} — ' + e(_frtypo.sep(lang).join(_BV.block_text(b_, lang) for b_ in comp["blocking"]))) + "</p>")   # R03-52 xj
    if not comp["comparable"]:
        o.append(f'<p class="mut">{e(vx("needed", lang))}{_frtypo.colon(lang)} {e((c.get("unresolved_basis") or {}).get("needed", ""))}</p>')
    ra, rb = c["results"]["a"], c["results"]["b"]
    pt = lambda t: "—" if not t else f'{tr(t.get("label")) or t.get("id")}' + (f' ({t["date"]})' if t.get("date") else "") + f'{_frtypo.colon(lang)} {TV._n(t.get("margin"), lang)}'   # R03-52 xj
    o.append(K.table(f'{vx("res", lang)} ({unit})', ["", lab(A), lab(B_)], [[e(vx("status", lang)), e(TV.x(ra["status"], lang)), e(TV.x(rb["status"], lang))],
                     [e(vx("first", lang)), e(pt(ra["first_failure"])), e(pt(rb["first_failure"]))], [e(vx("binding", lang)), e(pt(ra["min_any"])), e(pt(rb["min_any"]))],
                     [e(vx("end", lang)), e(pt(ra["terminal"])), e(pt(rb["terminal"]))]], numeric_from=9))
    br = c.get("bridge")
    if br and br.get("forward") is not None:
        o.append(bridge_html(br, lang, unit))
    elif br:
        o.append(f'<p>{e(vx(br["status"], lang))}</p>')
    o.append(f'<h3>{e(vx("changed", lang))}</h3><ul><li>{e(vx("case_in", lang))}{_frtypo.colon(lang)} {e(", ".join(key_label(k_, lang) for k_ in cl["case_inputs_changed"]) or "—")}</li><li>{e(vx("thesis_in", lang))}{_frtypo.colon(lang)} {e(", ".join(key_label(k_, lang) for k_ in cl["thesis_inputs_changed"]) or "—")}</li>'
             f'<li>{e(vx("meta", lang))}{_frtypo.colon(lang)} {e(", ".join(key_label(k_, lang) for k_ in cl["metadata_changed"][:12]) or "—")}</li></ul>')
    hp = desk.root / "theses" / "replays" / f"{tid}.json"
    if not comp["comparable"] and hp.exists():
        h = json.loads(hp.read_text()); at = h.get("attribution") or {}
        steps = "".join(f'<li>{e(tr(s_["step"]))}: {e(", ".join(f"{k}: {TV._n(v, lang)}" for k, v in (s_.get("contribution") or {}).items()))}</li>' for s_ in at.get("steps", []))
        o.append(f'<details><summary>{e(vx("hist", lang))}</summary><ul class="mut">{steps}</ul><p class="mut">{e(json.dumps(at.get("total"), ensure_ascii=False))}</p></details>')
    o.append(f'<details><summary>{e(vx("dl", lang))}</summary><p class="mut">{e(c["comparison_digest"][:16])} · {e(A["spec_digest"][:12])} → {e(B_["spec_digest"][:12])}</p></details>')
    qs = {k: v[0] for k, v in q.items() if k in ("tid", "a", "b", "sa", "sb")}
    o.append(f'<p><a href="{e(K.href("/review/versions.json", lang, qs))}">{e(vx("dl", lang))}</a> · <a href="{e(K.href("/thesis", lang, {"company": spec_b["entity"], "tid": tid}))}">{e(tid)}</a> · '
             f'<a href="{e(K.href("/review/versions", lang, {"fixture": "interaction"}))}">{e(FIX_T["fr" if lang == "fr" else "en"]["title"])}</a></p>')
    return K.shell(lang, f'{vx("title", lang)} — {tid}', "desk", "".join(o), qs, None)

# R03-43 xl: French typography (’ and U+00A0 before ; : ! ?) of this module's French display tables; keys, codes and stored records unchanged
from v9.delta import frtypo as _frtypo  # noqa: E402
from v9.delta import board_view as _BV  # noqa: E402  (R03-52 xj: block_text)
_frtypo.fr_tables(X, CX, SX, VX, FIX_T, RECON_W)
