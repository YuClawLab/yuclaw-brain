"""Evidence priority page (R03-11 W4). Questions first, grouped by what they can change, each with the witness pair behind it
and the concrete next source request. EN/FR, no script, escaped. Saving a pinned draft is a POST; viewing writes nothing."""
from __future__ import annotations

import json

from v9.delta import desk as K, priority as P, research as R, thesis as T, thesis_view as TV, workspace as w
from v9.delta.contracts import DeltaRefusal

X = {"en": {"title": "What to research next", "q": "Which unanswered question should I research next, and what difference could its answer make?",
            "banner": "Exact evaluation of alternatives already recorded. No probabilities, no expected value, no invented alternative. Nothing is accepted by viewing or saving this.", "base": "Current record", "statement": "Tested", "limits": "Limits", "cap": "At most {q} questions and {a} joint assignments per analysis.",
            "STRUCTURAL_BLOCKER": "Blocks a valid computation", "CAN_CHANGE_RESULT": "Can change the answer", "MARGIN_ONLY": "Changes a margin, not the answer", "NO_MODELED_EFFECT": "No modeled effect in this domain", "NOT_ANALYSED": "No alternatives recorded: still unknown",
            "kind": "Kind of question", "MISSING_DISCLOSURE": "missing disclosure", "AMBIGUOUS_INTERPRETATION": "ambiguous interpretation", "CONTRADICTORY_SOURCES": "contradictory sources", "MISSING_LOCATION": "missing extraction location", "OWNER_POLICY_CHOICE": "owner policy choice (a document cannot settle this)",
            "dep": "Depends on", "domain": "Alternatives tested", "witness": "Witness (only this answer differs)", "reason": "Why", "tie": "tied with", "next": "Next source request", "needed": "Needed", "entity": "Entity", "metric": "Metric", "period": "Period", "class": "Source class", "relevant": "Resolved when", "fc": "From the current record", "fc_base": "the answer {st}, tightest margin {m} {u}; condition {op} {th} over {f}–{t}", "fc_cur": "Current value", "fc_alone": "{lab} alone", "fc_chg": "change", "fc_rev": "At least one recorded answer reverses the current answer on its own.", "fc_norev": "No recorded answer reverses the current answer on its own.", "fc_ref": "the engine refuses this reading", "fc_note": "Each line changes this one input and keeps every other input as recorded now; it is not a probability.", "blk": "Blocked reading", "open": "open review record", "unit": "Unit",
            "excluded": "Excluded", "exq": "questions beyond the cap", "exa": "alternatives beyond the cap", "unav": "No alternatives recorded", "incomplete": "This analysis is not exhaustive of the listed alternatives; see Excluded.", "joint": "Neither change alone from the current reading flips the answer; together they can.", "explain_TERMINAL": "It moves the end balance but cannot repair an earlier failed payment.", "explain_END": "It moves the end balance; the tightest tested point does not change.", "explain_DESC": "Its alternatives differ in description only; the modeled values are the same.", "no_rec": "This question has no open review record for this thesis version.", "save": "Save this analysis as a pinned draft", "dl": "Download (JSON)", "saved": "Saved draft", "stale": "Pinned to an older thesis version. This draft is kept as recorded; analyse the current version separately.", "repro": "Recomputed: the same as when saved.", "notrepro": "Recomputed: differs from when saved.", "pin": "Pinned to", "fx": "Fictional interaction example", "back": "Back to the question", "ids": "Technical details", "status": "Status", "margin": "Tightest margin", "first": "Earliest failure"},
     "fr": {"title": "Quoi chercher ensuite", "q": "Quelle question sans réponse devrais-je explorer ensuite, et quelle différence sa réponse pourrait-elle faire ?",
            "banner": "Évaluation exacte d'alternatives déjà enregistrées. Pas de probabilités, pas de valeur attendue, aucune alternative inventée. Rien n'est accepté en consultant ou en enregistrant ceci.", "base": "Dossier actuel", "statement": "Testé", "limits": "Limites", "cap": "Au plus {q} questions et {a} affectations conjointes par analyse.",
            "STRUCTURAL_BLOCKER": "Empêche un calcul valide", "CAN_CHANGE_RESULT": "Peut changer la réponse", "MARGIN_ONLY": "Change une marge, pas la réponse", "NO_MODELED_EFFECT": "Sans effet modélisé dans ce domaine", "NOT_ANALYSED": "Aucune alternative enregistrée : toujours inconnu",
            "kind": "Type de question", "MISSING_DISCLOSURE": "information non publiée", "AMBIGUOUS_INTERPRETATION": "interprétation ambiguë", "CONTRADICTORY_SOURCES": "sources contradictoires", "MISSING_LOCATION": "emplacement d'extraction manquant", "OWNER_POLICY_CHOICE": "choix de politique du propriétaire (un document ne peut pas le trancher)",
            "dep": "Dépend de", "domain": "Alternatives testées", "witness": "Témoin (seule cette réponse diffère)", "reason": "Pourquoi", "tie": "à égalité avec", "next": "Prochaine demande de source", "needed": "À trouver", "entity": "Entité", "metric": "Mesure", "period": "Période", "class": "Type de source", "relevant": "Résolue lorsque", "fc": "Depuis le dossier actuel", "fc_base": "la réponse {st}, marge la plus serrée {m} {u} ; condition {op} {th} sur {f}–{t}", "fc_cur": "Valeur actuelle", "fc_alone": "{lab} seule", "fc_chg": "variation", "fc_rev": "Au moins une réponse enregistrée renverse à elle seule la réponse actuelle.", "fc_norev": "Aucune réponse enregistrée ne renverse à elle seule la réponse actuelle.", "fc_ref": "le moteur refuse cette lecture", "fc_note": "Chaque ligne change cette seule donnée et garde toutes les autres telles qu’enregistrées aujourd’hui ; ce n’est pas une probabilité.", "blk": "Lecture bloquée", "open": "ouvrir le dossier de revue", "unit": "Unité",
            "excluded": "Exclu", "exq": "questions au-delà du plafond", "exa": "alternatives au-delà du plafond", "unav": "Aucune alternative enregistrée", "incomplete": "Cette analyse n'est pas exhaustive des alternatives listées ; voir Exclu.", "joint": "Aucun des deux changements seul depuis la lecture actuelle ne fait basculer la réponse ; ensemble, ils le peuvent.", "explain_TERMINAL": "Il déplace le solde final mais ne peut pas réparer un paiement antérieur non couvert.", "explain_END": "Il déplace le solde final ; le point testé le plus serré ne change pas.", "explain_DESC": "Ses alternatives ne diffèrent que par la description ; les valeurs modélisées sont identiques.", "no_rec": "Aucun dossier de revue ouvert pour cette question à cette version.", "save": "Enregistrer cette analyse comme brouillon épinglé", "dl": "Télécharger (JSON)", "saved": "Brouillon enregistré", "stale": "Épinglé à une version antérieure de la thèse. Ce brouillon reste tel quel ; analysez la version actuelle séparément.", "repro": "Recalculé : identique à l'enregistrement.", "notrepro": "Recalculé : diffère de l'enregistrement.", "pin": "Épinglé à", "fx": "Exemple d'interaction fictif", "back": "Retour à la question", "ids": "Détails techniques", "status": "Statut", "margin": "Marge la plus serrée", "first": "Premier manque"}}


def x(k, lang):
    return X["fr" if lang == "fr" else "en"][k]


def _overlay(desk) -> dict:
    ov = desk.root / "review" / "overlay.json"
    return json.loads(ov.read_text())["items"] if ov.exists() else {}


def _analysis(desk, tid, rec, spec, case):
    return P.analyse_thesis(spec, case, thesis_id=tid, version=rec["version"], overlay=_overlay(desk))


def _load(desk, tkr, q):
    got = TV.load(desk, tkr, q)
    if got is None:
        raise DeltaRefusal("DESK", "no thesis for this company")
    st, tid, rec, case = got
    return tid, rec, rec["spec"], case


def export(desk, lang, tkr, q) -> bytes:
    if q.get("id"):
        return (json.dumps(R.ResearchStore(desk.root).get(q["id"][0])["body"], indent=1, ensure_ascii=False, sort_keys=True, default=str) + "\n").encode("utf-8")
    tid, rec, spec, case = _load(desk, tkr, q); a = _analysis(desk, tid, rec, spec, case)
    return (json.dumps(a, indent=1, ensure_ascii=False, sort_keys=True, default=str) + "\n").encode("utf-8")


def save_post(desk, form) -> dict:
    tkr = (form.get("company") or "").strip().upper(); q = {"tid": [form.get("tid", "")], "v": [form.get("v", "")]}
    tid, rec, spec, case = _load(desk, tkr, q)
    from v9.delta import operations as O
    with O.track(desk.root, "PRIORITY_EVALUATION", {"thesis": tid, "version": rec["version"], "spec": spec["spec_digest"]}, label=f"{tid} v{rec['version']} evidence priority") as t:
        t.phase("CALCULATING"); a = _analysis(desk, tid, rec, spec, case)
        t.phase("WRITING"); r = R.ResearchStore(desk.root).save("PRIORITY", a, name=f"{tid} v{rec['version']} evidence priority"); t.done({"record": r["id"]})
    return r


def _excl(a):
    return "; ".join(i_["question"] + ": " + i_["alternative"] for i_ in a["excluded_alternatives"]) or "—"


def _sentence(t) -> str:
    """R03-48 wj (R0348-WJ-PRIOFR-01): a stored limit phrase shown as a sentence (capital first letter, final full stop); the stored text is unchanged."""
    t = str(t or "").strip()
    return (t[:1].upper() + t[1:] + ("" if t.endswith((".", "!", "?")) else ".")) if t else ""


def _q_text(tr, q):
    return tr(q.get("text"))


def _threshold_link(desk, lang, tkr, t, q) -> str:
    """R03-42 we (R0342-WE-PRIO-THRESHOLD): a question that can change the answer through one input links to the exact search for the
    value of that input at which the answer changes, over the range its recorded alternatives span (no reconstructed ids). Reads only."""
    if not t or q.get("category") not in ("CAN_CHANGE_RESULT", "MARGIN_ONLY") or len((q.get("dependency") or {}).get("engine_inputs") or []) != 1:
        return ""
    path = q["dependency"]["engine_inputs"][0]
    try:
        from v9.delta import qinverse as Q
        st = TV.store_for(desk); rec = st.get(t["id"], int(t["version"])); spec = rec["spec"]; case = st.case(spec["case"]["digest"])
        if not T.spec_full(spec) or not any(v_["path"] == path and v_["may_vary"] for v_ in Q.variables(spec, case)):
            return ""
        qq = next(x_ for x_ in P.questions_from_spec(spec, case, thesis_id=t["id"]) if x_["id"] == q["id"])
        vals = [ch["value"] for c_ in qq["candidates"] for ch in c_["changes"]]
        if not vals or any(ch.get("op") != "set" for c_ in qq["candidates"] for ch in c_["changes"]):
            return ""
        lo, hi = min(vals, key=w.q), max(vals, key=w.q)
    except (DeltaRefusal, KeyError, ValueError, TypeError, StopIteration, ArithmeticError):
        return ""
    href = K.href("/question/inverse", lang, {"tid": t["id"], "v": t["version"], "p": path, "lo": lo, "hi": hi, "cap": "200", "go": "1"})
    if q.get("category") == "MARGIN_ONLY":                                     # IR42-211: no recorded reading changes the answer; the link checks the range, it promises no value
        txt = (f"Vérifier si une valeur de {path} entre les lectures enregistrées ({lo} à {hi}) change la réponse (ces lectures ne changent que la marge) →" if lang == "fr"
               else f"Check whether any value of {path} between the recorded readings ({lo} to {hi}) changes the answer (these readings change only the margin) →")
    else:
        txt = (f"Chercher la valeur exacte de {path} à laquelle la réponse change, entre les lectures enregistrées ({lo} à {hi})\u00a0; la recherche peut n’en trouver aucune →" if lang == "fr"
               else f"Search for the exact value of {path} at which the answer changes, between the recorded readings ({lo} to {hi}); the search may find none →")
    return f'<p class="noprint"><a data-threshold-link="{K.esc(q["id"])}" href="{K.esc(href)}">{K.esc(txt)}</a></p>'


def _asg_text(a, asg, tr) -> str:
    """R03-45 zf (ZF-D02): a tested assignment in the customer's words (each question's recorded answer label), not the machine ids."""
    labels = {q["id"]: {c["id"]: c.get("label") for c in q.get("candidates") or []} for q in a.get("questions") or []}
    return " · ".join(str(tr(labels.get(k, {}).get(v)) or v) for k, v in sorted((asg or {}).items()))


_BLK_FR = ((r"^available (\S+) is after the cutoff (\S+)$", "disponible le {0}, après la date limite {1}"),
           (r"^candidates use different units: (.+)$", "les alternatives utilisent des unités différentes\u00a0: {0}"),       # R03-48 lead (ZG-D13)
           (r"^(\S+) vs the analysis unit (\S+)$", "{0} au lieu de l’unité de l’analyse {1}"),
           (r"^(\S+) is not a supported financing policy$", "{0} n’est pas une règle de financement prise en charge"),
           (r"^(\S+) vs (\S+)$", "{0} au lieu de {1}"),
           (r"^available (\S+) is not established at or before the cutoff (\S+) \(the recorded times overlap or cannot be read\)$",
            "disponible le {0} : il n’est pas établi que ce soit au plus tard à la date limite {1} (les heures enregistrées se chevauchent ou sont illisibles)"))


def _blocker_fr(b) -> str:
    """R03-45 zf: the French reading of a chronology blocker (stored detail stays in English; dates and ids keep their bytes)."""
    import re as _re
    d = str(b.get("detail") or "")
    for pat, tpl in _BLK_FR:
        m = _re.match(pat, d)
        if m:
            d = tpl.format(*m.groups()); break
    return f'{_BLK_KIND_FR.get(b.get("kind"), b.get("kind"))}' + (f' ({b["candidate"]})' if b.get("candidate") else "") + f' : {d}'


_BLK_KIND_FR = {"CHRONOLOGY": "Chronologie", "ENGINE_REFUSED": "Calcul refusé", "INCOMPATIBLE_UNITS": "Unités incompatibles", "INCOMPATIBLE_UNIT": "Unité incompatible",
                "INCOMPARABLE_HORIZON": "Horizon non comparable", "UNSUPPORTED_POLICY": "Règle non prise en charge"}


def reason_text(q, lang, tr) -> str:
    """R03-48 lead (ZG-D13): the 'Why' line. A structural blocker's stored reason is an English sentence composed from its blockers;
    in French it is read again from the stored blockers (_blocker_fr), so no English engine text reaches a French page. The stored
    record keeps its bytes; English pages and every other reason are unchanged (tr() already translates the fixed sentences)."""
    if lang == "fr" and q.get("blockers") and q.get("category") == "STRUCTURAL_BLOCKER":
        return "\u00a0; ".join(_blocker_fr(b) for b in q["blockers"])
    return tr(q.get("reason"))


def _from_current_html(cur, q, a, lang, unit) -> str:
    """R03-45 zf (order s23, ZF-D03): the current value, the condition and what each recorded answer does alone from the current record."""
    fq = ((cur or {}).get("questions") or {}).get(q["id"])
    if not fq:
        return ""
    e = K.esc; tr = lambda v: TV.tr(v, lang); b = cur["base"]; cond = (a.get("thesis") or {}).get("condition") or {}
    head = x("fc_base", lang).format(st=TV.x(b["status"], lang).lower(), m=TV._n(b.get("margin"), lang), u=unit, op={">=": "≥", "<=": "≤"}.get(cond.get("operator"), cond.get("operator") or "—"), th=cond.get("threshold", "—"), f=cond.get("from", "—"), t=cond.get("through", "—"))
    o = [f'<div data-from-current="{e(q["id"])}"><p><strong>{e(x("fc", lang))}</strong>{_frtypo.colon(lang)} {e(head)}</p>']
    if fq["current_values"]:
        o.append(f'<p class="mut">{e(x("fc_cur", lang))}{_frtypo.colon(lang)} ' + " · ".join(f'<span data-current-path="{e(v_["path"])}">{e(v_["path"])} = {e(TV._n(v_["value"], lang) if v_["value"] is not None else "—")}</span>' for v_ in fq["current_values"]) + "</p>")
    li = []
    for r in fq["alone"]:
        lab = x("fc_alone", lang).format(lab=tr(r["label"]))
        if r.get("refused"):
            li.append(f'<li data-alone-q="{e(q["id"])}" data-alone-cand="{e(r["candidate"])}" data-alone-status="REFUSED">{e(lab)} → {e(x("fc_ref", lang))} ({e(r["refused"])})</li>'); continue
        d_ = r.get("delta"); dtxt = ("+" if d_ and not d_.startswith("-") and w.num(d_) != 0 else "") + TV._n(d_, lang) if d_ is not None else "—"
        li.append(f'<li data-alone-q="{e(q["id"])}" data-alone-cand="{e(r["candidate"])}" data-alone-status="{e(r["status"])}" data-alone-margin="{e(r.get("margin"))}" data-alone-reverses="{"1" if r["reverses"] else "0"}">'
                  f'{e(lab)} → {e(TV.x(r["status"], lang))}, {e(TV._n(r.get("margin"), lang))} {e(unit)} ({e(x("fc_chg", lang))} {e(dtxt)})</li>')
    o.append("<ul>" + "".join(li) + "</ul>")
    o.append(f'<p data-alone-any-reverses="{"1" if fq["any_alone_reverses"] else "0"}">{e(x("fc_rev" if fq["any_alone_reverses"] else "fc_norev", lang))} <span class="mut">{e(x("fc_note", lang))}</span></p></div>')
    return "".join(o)


WHY = {"en": {"why": "Why it differs: the same saved inputs, recalculated by this version, give a different reading. Nothing was changed: this saved draft is kept exactly as recorded, and the sections below show it as it was saved. A common cause is a calculation rule corrected after the draft was saved (for example, a document's availability time is now compared with the cutoff as a moment in time, time zone included).",
              "item": "{q} — when saved: {was}; now: {now}", "absent": "not in this analysis", "next": "Open the current analysis", "next2": "and save it again if you want a record of the current reading.",
              "same": "Each question reads as it did; the difference is in the tested assignments."},
       "fr": {"why": "Pourquoi cela diffère\u00a0: les mêmes données enregistrées, recalculées par cette version, donnent une lecture différente. Rien n’a été modifié\u00a0: ce brouillon enregistré est conservé tel quel, et les sections ci-dessous le montrent tel qu’il a été enregistré. Cause fréquente\u00a0: une règle de calcul corrigée après l’enregistrement (par exemple, l’heure de disponibilité d’un document est désormais comparée à la date limite comme un instant, fuseau horaire compris).",
              "item": "{q} — à l’enregistrement\u00a0: {was}\u00a0; maintenant\u00a0: {now}", "absent": "absente de cette analyse", "next": "Ouvrir l’analyse actuelle", "next2": "et l’enregistrer de nouveau pour garder la lecture actuelle.",
              "same": "Chaque question se lit comme avant\u00a0; la différence porte sur les affectations testées."}}


def _why_html(lang, tkr, t, diffs) -> str:
    """R03-45 zg (ZG-D01): a saved draft that no longer reproduces says why, what reads differently and what to do (EN/FR)."""
    e = K.esc; W_ = WHY["fr" if lang == "fr" else "en"]; tr = lambda v: TV.tr(v, lang)  # noqa: E731

    def reading(r, other=None):
        if r is None:
            return W_["absent"]
        bl = "; ".join((_blocker_fr(b) if lang == "fr" else str(b.get("detail") or b.get("kind") or "")) for b in r.get("blockers") or [])
        kd = r.get("kind") if other is not None and r.get("kind") and r.get("kind") != other.get("kind") else None   # R03-45 lead (ZG-D14): the kind, only when it changed
        return x(r["category"], lang) + (f" ({bl})" if bl else "") + (f" — {x('kind', lang).lower()}: {x(kd, lang)}" if kd else "")
    li = "".join(f'<li data-why-q="{e(d["id"])}">{e(W_["item"].format(q=tr(d.get("text")) or d["id"], was=reading(d["saved"], d["now"]), now=reading(d["now"], d["saved"])))}</li>' for d in diffs)
    link = f'<a href="{e(K.href("/thesis/priority", lang, {"company": tkr, "tid": t["id"], "v": t["version"]}))}">{e(W_["next"])}</a> {e(W_["next2"])}' if t else ""
    return (f'<section data-why-not-reproduced="1"><p>{e(W_["why"])}</p>' + (f"<ul class=c>{li}</ul>" if li else f'<p class="mut">{e(W_["same"])}</p>') + f"<p>{link}</p></section>")


def _render(desk, lang, tkr, a, *, saved=None, reproduced=None, csrf=None, stale=False, cur=None, why=None) -> list[str]:
    e = K.esc; tr = lambda v: TV.tr(v, lang); t = a.get("thesis")
    unit = (t or {}).get("unit", "—")
    o = [f'<p class="banner">{e(x("q", lang))}</p>', f'<p class="mut">{e(x("banner", lang))}</p>']
    if t:
        o.append(f'<p><strong>{e(t["id"])} v{e(t["version"])}</strong> · {e(x("base", lang))}{_frtypo.colon(lang)} {e(TV.x((a.get("base") or {}).get("status", "UNRESOLVED"), lang))} · {e(x("margin", lang))}{_frtypo.colon(lang)} {e(TV._n((a.get("base") or {}).get("margin"), lang))} {e(unit)}</p>')
    if saved:
        o.append(f'<p class="flash" role="status">{e(x("saved", lang))} {e(saved["id"])} r{e(saved["revision"])}. {e(x("stale", lang)) if stale else (e(x("repro", lang)) if reproduced else e(x("notrepro", lang)))}</p>')
        if why is not None and not stale and not reproduced:
            o.append(_why_html(lang, tkr, t, why))
    o.append(f'<p><strong>{e(x("statement", lang))}</strong>{_frtypo.colon(lang)} {e(tr(a["statement"]))}</p>')
    if not a["complete"]:
        o.append(f'<p class="flash" role="status">{e(x("incomplete", lang))}</p>')
    for cat in P.CATEGORIES:
        qs = [q for q in a["questions"] if q["category"] == cat]
        if not qs:
            continue
        o.append(f'<section aria-labelledby="c-{cat}"><h2 id="c-{cat}">{e(x(cat, lang))}</h2>')
        for q in qs:
            bits = [f'<h3>{e(_q_text(tr, q))}</h3>', f'<p class="mut">{e(x("kind", lang))}{_frtypo.colon(lang)} {e(x(q.get("kind") or "MISSING_DISCLOSURE", lang))}' + (f' · {e(x("tie", lang))} {e(", ".join(q["tied_with"]))}' if q.get("tied_with") else "") + "</p>"]
            bits.append(f'<p><strong>{e(x("reason", lang))}</strong>{_frtypo.colon(lang)} {e(reason_text(q, lang, tr))}</p>')
            if lang == "fr" and q.get("blockers") and q.get("category") != "STRUCTURAL_BLOCKER":
                bits.append("".join(f'<p class="mut" data-blocker="{e(b_.get("kind"))}">{e(x("blk", lang))}{_frtypo.colon(lang)} {e(_blocker_fr(b_))}</p>' for b_ in q["blockers"]))
            bits.append(_from_current_html(cur, q, a, lang, unit))
            expl = {"TERMINAL_ONLY_CANNOT_CURE_EARLIER_FAILURE": "explain_TERMINAL", "END_BALANCE_ONLY": "explain_END", "DESCRIPTION_ONLY": "explain_DESC"}.get(q.get("explanation"))
            if expl:
                bits.append(f'<p class="mut">{e(x(expl, lang))}</p>')
            if (q.get("interaction") or {}).get("joint_only"):
                bits.append(f'<p class="flash" role="status">{e(x("joint", lang))}</p>')
            if q.get("dependency"):
                from v9.delta import qinverse_view as _QIV                       # R03-48 wj (R0348-WJ-PRIOFR-01): engine input paths in words, the model text in the page language
                d = q["dependency"]; dep_txt = ", ".join(_QIV.label(str(p_), lang) for p_ in d.get("engine_inputs") or []) or str(tr(d.get("model") or ""))
                bits.append(f'<p class="mut">{e(x("dep", lang))}{_frtypo.colon(lang)} {e(dep_txt)} · {e(x("domain", lang))}{_frtypo.colon(lang)} {e(", ".join(str(tr(c.get("label"))) for c in q["candidates"]))}</p>')
            w_ = q.get("witness")
            if w_:
                row = lambda s_: f'{_asg_text(a, s_["assignment"], tr)} → {TV.x(s_["status"], lang)}, {TV._n(s_.get("margin"), lang)} {unit}'      # R03-45 zf (ZF-D02): labels, not {'U-fee': 'r0'}
                bits.append(f'<details><summary>{e(x("witness", lang))}</summary><ul><li>{e(row(w_["a"]))}</li><li>{e(row(w_["b"]))}</li></ul></details>')
            bits.append(_threshold_link(desk, lang, tkr, t, q))
            ns = q.get("next_source")
            if ns:
                rows = [[e(x("needed", lang)), e(tr(ns.get("needed")))], [e(x("entity", lang)), e(ns.get("entity"))], [e(x("metric", lang)), e(tr(ns.get("metric")))], [e(x("period", lang)), e(", ".join(ns.get("period") or []) or "—")], [e(x("class", lang)), e(tr(ns.get("source_class")) or "—")], [e(x("relevant", lang)), e(tr(ns.get("relevant_answer")) or "—")]]
                bits.append(f'<details><summary>{e(x("next", lang))}</summary>' + K.table(x("next", lang), ["", ""], rows, numeric_from=9) + "</details>")
            m = q.get("matter")
            if m and t:
                from v9.delta import review_view as RV
                exists = t["id"] in RV.THESES
                bits.append(f'<p><a href="{e(K.href("/review/workspace", lang, {"matter": RV.R.matter_id(m["entity"], m["uid"])}))}">{e(x("open", lang))}</a></p>' if exists else f'<p class="mut">{e(x("no_rec", lang))}</p>')
            o.append("<article>" + "".join(bits) + "</article>")
        o.append("</section>")
    if a.get("excluded_questions") or a.get("excluded_alternatives"):
        o.append(f'<h2>{e(x("excluded", lang))}</h2><ul><li>{e(x("exq", lang))}{_frtypo.colon(lang)} {e(", ".join(a["excluded_questions"]) or "—")}</li><li>{e(x("exa", lang))}{_frtypo.colon(lang)} {e(_excl(a))}</li></ul>')
    o.append(f'<p class="mut">{e(x("cap", lang).format(q=P.MAX_QUESTIONS, a=P.MAX_ASSIGNMENTS))} {e(_sentence(tr(a["ordering"])))} {e(_sentence(tr(a["scope"])))}</p>')
    o.append(f'<details><summary>{e(x("ids", lang))}</summary><p class="mut">{e(a["analysis_digest"])}{" · " + e(t["spec_digest"]) if t else ""}</p></details>')
    return o


EMPTY = ("This question records no open questions with alternative readings, so there is nothing to rank. Its answer can still change with its assumptions: the question page links to the exact search and the cash trace.",
         "Cette question n’enregistre aucune question ouverte avec des lectures possibles\u00a0; il n’y a donc rien à classer. Sa réponse peut encore changer selon ses hypothèses\u00a0: la page de la question renvoie à la recherche exacte et à la trace de trésorerie.")


def v_priority(desk, lang, tkr, q, csrf=None) -> bytes:
    e = K.esc
    if q.get("fixture"):
        return v_fixture(lang)
    if q.get("id"):
        return _reopen(desk, lang, q.get("id")[0], tkr, csrf)
    try:
        tid, rec, spec, case = _load(desk, tkr, q)
    except DeltaRefusal as exc:
        return K.refused(K.shell(lang, x("title", lang), "thesis", f'{K.refusal_html(exc, lang)}', {}, tkr), exc)
    try:
        a = _analysis(desk, tid, rec, spec, case)
    except DeltaRefusal as exc:                                                  # R03-38 W04: say it in the page's language and keep the way back (was English-only and a dead end)
        msg = EMPTY[lang == "fr"] if exc.code == "PRIORITY_EMPTY" else K.refusal_line(exc, lang)                     # R03-40 wb: the cause and next action in the page's language
        back = f'<p class="noprint"><a href="{e(K.href("/thesis", lang, {"company": tkr, "tid": tid, "v": rec["version"]}))}">{e(x("back", lang))}</a></p>'
        from v9.delta import qinverse_view as QIV
        st0 = T.evaluate(spec, case, T.engine_assumptions(spec))["status"]
        return K.shell(lang, x("title", lang), "thesis", f'<p class="flash" role="status" data-priority="{e(exc.code)}">{e(msg)}</p>' + QIV.journey_html(tkr, tid, rec["version"], spec, st0, lang, here="/thesis/priority") + back, {"company": tkr, "tid": tid, "v": rec["version"]}, tkr)
    o = _render(desk, lang, tkr, a, csrf=csrf, cur=_cur(spec, case, a))
    if csrf:
        o.append(f'<form method="post" action="/thesis/priority/save?lang={e(lang)}"><input type="hidden" name="csrf" value="{K.esc_exact(csrf)}"><input type="hidden" name="company" value="{K.esc_exact(tkr)}"><input type="hidden" name="tid" value="{K.esc_exact(tid)}"><input type="hidden" name="v" value="{K.esc_exact(rec["version"])}"><button>{e(x("save", lang))}</button></form>')
    o.append(f'<p><a href="{e(K.href("/thesis/priority.json", lang, {"company": tkr, "tid": tid, "v": rec["version"]}))}">{e(x("dl", lang))}</a> · <a href="{e(K.href("/thesis", lang, {"company": tkr, "tid": tid, "v": rec["version"]}))}">{e(x("back", lang))}</a> · <a href="{e(K.href("/thesis/priority", lang, {"company": tkr, "fixture": "interaction"}))}">{e(x("fx", lang))}</a></p>')
    if T.spec_full(spec):                                                       # R03-38 W04: from evidence priority back to the exact search
        o.append(f'<p class="noprint"><a data-journey-link="inverse" href="{e(K.href("/question/inverse", lang, {"tid": tid, "v": rec["version"]}))}">{e("Ce qu’une hypothèse doit devenir (recherche exacte) →" if lang == "fr" else "What one assumption must become (exact search) →")}</a> · <a data-journey-link="trace" href="{e(K.href("/thesis/trace", lang, {"company": tkr, "tid": tid, "v": rec["version"]}))}">{e("Où la trésorerie manque →" if lang == "fr" else "Where the cash runs short →")}</a></p>')
    return K.shell(lang, x("title", lang), "thesis", "".join(o), {"company": tkr, "tid": tid, "v": rec["version"]}, tkr)


def _cur(spec, case, a):
    try:
        return P.from_current(spec, case, a)
    except (DeltaRefusal, KeyError, TypeError, ValueError, ArithmeticError):        # a reading that cannot be made is left out, never guessed
        return {}


def _reopen(desk, lang, rid, tkr, csrf) -> bytes:
    e = K.esc; st_r = R.ResearchStore(desk.root)
    try:
        r = st_r.get(rid)
    except DeltaRefusal as exc:
        return K.refused(K.shell(lang, x("title", lang), "desk", f'{K.refusal_html(exc, lang)}', {}, tkr), exc)
    a = r["body"]; t = a["thesis"]; st = TV.store_for(desk); tid, ver = t["id"], t["version"]; spec = st.get(tid, ver)["spec"]; case = st.case(spec["case"]["digest"]); rp = P.replay(spec, case, a, overlay=_overlay(desk))   # R03-45 lead (ZG-D14): read against the overlay saving used
    latest = st.get(tid)["version"]
    o = _render(desk, lang, tkr or spec["entity"], a, saved=r, reproduced=rp["status"] == "REPRODUCED", stale=latest != ver, cur=_cur(spec, case, a), why=rp.get("differences"))
    o.append(f'<p class="mut">{e(x("pin", lang))} {e(tid)} v{e(ver)}.</p>')
    return K.shell(lang, x("title", lang), "thesis", "".join(o), {"id": rid}, tkr or spec["entity"])


def v_fixture(lang) -> bytes:
    e = K.esc; qs, ev = P.fixture_interaction(); a = P.analyse(qs, ev)
    note = {"en": "FICTIONAL: margin = x + y − 100, x in {60, 80}, y in {10, 30}. One passing assignment out of four tested assignments; that is a count, not a 25 percent chance.", "fr": "FICTIF\u00a0: marge = x + y − 100, x dans {60, 80}, y dans {10, 30}. Une affectation qui passe sur quatre testées\u00a0; c’est un décompte, pas une probabilité de 25 pour cent."}["fr" if lang == "fr" else "en"]
    o = [f'<p class="flash" role="status"><strong>{e(note)}</strong></p>'] + _render(None, lang, "", dict(a, thesis=None))
    o.append(K.table(x("domain", lang), ["x", "y", x("margin", lang), x("status", lang)], [[e(r["assignment"]["x"]), e(r["assignment"]["y"]), e(r["margin"]), e(TV.x(r["status"], lang))] for r in a["rows"]], numeric_from=2))
    return K.shell(lang, x("fx", lang), "desk", "".join(o), {"fixture": "interaction"}, None)

# R03-43 xl: French typography (’ and U+00A0 before ; : ! ?) of this module's French display tables; keys, codes and stored records unchanged
from v9.delta import frtypo as _frtypo  # noqa: E402
_frtypo.fr_tables(X)
