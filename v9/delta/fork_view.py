"""Browser page for complete forks (V10 R03-15 S3). Choose a checkpoint, preview exactly what is copied (new ids), referenced
(unchanged) or refused, then save. A fork interrupted part-way is listed as incomplete and can be completed; it is never
shown as a complete project. Owner decisions are never inherited."""
from __future__ import annotations

import json

from v9.delta import desk as K, pfork as PF, project_view as V, research as R, rproject as P
from v9.delta.contracts import DeltaRefusal

e = K.esc
T = {"en": {"h": "Fork from a checkpoint", "lead": "A fork copies everything the checkpoint's project depended on at the versions saved then — calendars, financing drafts, funding plans, comparisons, witnesses, context bindings, briefs — into a new draft project with new ids. Questions and source documents stay referenced, not copied. Owner decisions are never inherited.",
            "ck": "Checkpoint", "name": "Name of the new project", "preview": "Preview the fork", "save": "Create the fork", "cancel": "Cancel (nothing is written)", "copy": "copied (new id)", "ref": "referenced (unchanged)", "refuse": "refused", "undeclared": "refused: type without a declared rule",
            "rule": "Rule", "old": "Record (version)", "new": "New id (predicted)", "sel": "Versions selected by", "pinned": "the revisions pinned in this checkpoint", "legacy": "older checkpoint without pins: the latest revision written before the checkpoint in the store",
            "unres": "Required records that cannot be found — the fork is refused", "refused_h": "Records that cannot be copied as they are — the fork is refused", "docs": "Source documents (referenced by hash, never copied)", "members": "Other references",
            "done": "Fork created", "verify": "Check after the fork (before any edit)", "proj_eq": "financial projection equal", "prov": "provenance names the source", "refs": "references point at the copies", "open": "Open the new project",
            "incomplete": "Incomplete forks (interrupted)", "complete_it": "Complete this fork", "none_ck": "This project has no checkpoint yet; save one on the Checkpoints page first.", "back": "Back to the project", "tech": "Technical details", "yes": "yes", "no": "no",
            "not_decision": "Draft only. Nothing here reviews a fact, adopts a source, approves anything or recommends a transaction."},
     "fr": {"h": "Bifurquer depuis un point de contrôle", "lead": "Une bifurcation copie tout ce dont dépendait le projet au point de contrôle, aux versions alors enregistrées — calendriers, options de financement, plans de financement, comparaisons, témoins, contextes de cellules, notes — dans un nouveau projet provisoire avec de nouveaux identifiants. Les questions et documents sources restent référencés, non copiés. Aucune décision du propriétaire n’est héritée.",
            "ck": "Point de contrôle", "name": "Nom du nouveau projet", "preview": "Prévisualiser la bifurcation", "save": "Créer la bifurcation", "cancel": "Annuler (rien n’est écrit)", "copy": "copié (nouvel id)", "ref": "référencé (inchangé)", "refuse": "refusé", "undeclared": "refusé\u00a0: type sans règle déclarée",
            "rule": "Règle", "old": "Enregistrement (version)", "new": "Nouvel id (prévu)", "sel": "Versions choisies selon", "pinned": "les révisions épinglées dans ce point de contrôle", "legacy": "ancien point de contrôle sans épingles\u00a0: la dernière révision écrite avant lui dans le registre",
            "unres": "Enregistrements requis introuvables — la bifurcation est refusée", "refused_h": "Enregistrements qui ne peuvent pas être copiés tels quels — la bifurcation est refusée", "docs": "Documents sources (référencés par empreinte, jamais copiés)", "members": "Autres références",
            "done": "Bifurcation créée", "verify": "Vérification après la bifurcation (avant toute modification)", "proj_eq": "projection financière identique", "prov": "la provenance nomme la source", "refs": "les références visent les copies", "open": "Ouvrir le nouveau projet",
            "incomplete": "Bifurcations incomplètes (interrompues)", "complete_it": "Terminer cette bifurcation", "none_ck": "Ce projet n’a pas encore de point de contrôle\u00a0; enregistrez-en un dans la page Points de contrôle.", "back": "Retour au projet", "tech": "Détails techniques", "yes": "oui", "no": "non",
            "not_decision": "Provisoire uniquement. Rien ici ne valide un fait, n’adopte une source, n’approuve quoi que ce soit ni ne recommande une opération."}}
REFUSALS_FR = {"FORK_REFUSED": "La bifurcation est refusée\u00a0: un enregistrement requis manque ou ne peut pas être copié tel quel (par exemple un calendrier à migrer vers payment-calendar/3). Rien n’a été écrit.", "FORK_STALE_PREVIEW": "Le registre ou la fermeture a changé depuis l’aperçu\u00a0; prévisualisez à nouveau. Rien n’a été écrit.", "FORK_INPUT": "Point de contrôle inconnu dans ce registre."}


def t(k, lang):
    return T["fr" if lang == "fr" else "en"][k]


def refusal(exc, lang):
    code = getattr(exc, "code", None)
    if lang == "fr" and code in REFUSALS_FR:
        return REFUSALS_FR[code]
    return V.refusal(exc, lang)


def q1(q, k, d=""):
    return V.q1(q, k, d)


def shell(lang, body, q, flash=None):
    return K.shell(lang, t("h", lang), "projects", f'<p class="banner">{e(t("not_decision", lang))}</p>' + body, q, flash=flash)


KW = {"en": {"SCHEDULE": "payment calendar", "FINANCING": "financing alternative", "FIN_COMPARISON": "financing comparison", "WITNESS": "recovery witness", "CONTEXT_BINDING": "source context of a cell", "CITATION_CONTEXT": "citation context", "SUPPORT_PACKET": "support packet",
             "NOTE": "brief or note", "FUNDING_PLAN": "funding plan", "BRIDGE": "period bridge", "RECONCILIATION": "source comparison", "FRONTIER": "boundary exploration", "WORKPLAN": "source questions", "CONFLICT_NOTE": "conflict note", "BOARD": "comparison board", "BATCH": "batch preview", "TEMPLATE": "template",
             "QUESTION": "question", "ETF": "fund", "COMPANY": "company", "SOURCE_REQUEST": "source request", "WB_RETURN": "returned workbook", "SCENARIO": "scenario", "BRIEF": "brief", "REVIEW_SESSION": "owner review session", "CORRECTION": "draft correction"},
      "fr": {"SCHEDULE": "calendrier de paiements", "FINANCING": "option de financement", "FIN_COMPARISON": "comparaison de financement", "WITNESS": "témoin de redressement", "CONTEXT_BINDING": "contexte source d’une cellule", "CITATION_CONTEXT": "contexte de citation", "SUPPORT_PACKET": "dossier d’appui",
             "NOTE": "note", "FUNDING_PLAN": "plan de financement", "BRIDGE": "pont entre périodes", "RECONCILIATION": "comparaison de sources", "FRONTIER": "exploration des limites", "WORKPLAN": "questions documentaires", "CONFLICT_NOTE": "note de conflit", "BOARD": "tableau de comparaison", "BATCH": "aperçu par lot", "TEMPLATE": "modèle",
             "QUESTION": "question", "ETF": "fonds", "COMPANY": "société", "SOURCE_REQUEST": "demande de source", "WB_RETURN": "classeur retourné", "SCENARIO": "scénario", "BRIEF": "note", "REVIEW_SESSION": "séance de revue du propriétaire", "CORRECTION": "correction provisoire"}}


def kw(k, lang):
    return KW["fr" if lang == "fr" else "en"].get(k, k.lower().replace("_", " "))


def _rule(r, lang):
    if r == "QUOTATION_NOT_DECLARED":                                            # R03-41 (IR41-S2-02)
        return QUOTATION_NOT_DECLARED["fr" if lang == "fr" else "en"]
    return {"COPY": t("copy", lang), "REFERENCE": t("ref", lang), "REFUSE": t("refuse", lang)}.get(r, t("undeclared", lang))


QUOTATION_NOT_DECLARED = {"en": "a payment calendar in an older format whose rate is stated as item currency per calendar currency; versions before R03-38 would multiply it, so it is not copied as it is. Open the calendar, migrate it to payment-calendar/3, save a new checkpoint, then fork that checkpoint",
                          "fr": "un calendrier de paiements dans un format ancien dont le taux est indiqué en devise de l’élément par devise du calendrier\u00a0; les versions antérieures à R03-38 le multiplieraient, il n’est donc pas copié tel quel. Ouvrez le calendrier, migrez-le vers payment-calendar/3, enregistrez un nouveau point de contrôle, puis bifurquez à partir de celui-ci"}


def lang_(lang):
    return "fr" if lang == "fr" else "en"


NOT_RESUMABLE = {"en": {"CLOSURE_REFUSED": "This interrupted fork cannot be completed by this version: its checkpoint holds records that a fork no longer copies as they are.",
                        "CLOSURE_CHANGED": "This interrupted fork cannot be completed by this version: what its checkpoint depends on is now determined differently than when the fork started.",
                        "CHECKPOINT_UNREADABLE": "This interrupted fork cannot be completed by this version: its checkpoint cannot be read.",
                        "kept": "The records it already wrote are kept as they are and nothing is deleted. To fork this project, preview a new fork from a checkpoint, resolve what it lists, then create it."},
                 "fr": {"CLOSURE_REFUSED": "Cette bifurcation interrompue ne peut pas être terminée par cette version\u00a0: son point de contrôle contient des enregistrements qu’une bifurcation ne copie plus tels quels.",
                        "CLOSURE_CHANGED": "Cette bifurcation interrompue ne peut pas être terminée par cette version\u00a0: ce dont dépend son point de contrôle est maintenant déterminé autrement qu’au début de la bifurcation.",
                        "CHECKPOINT_UNREADABLE": "Cette bifurcation interrompue ne peut pas être terminée par cette version\u00a0: son point de contrôle ne peut pas être lu.",
                        "kept": "Les enregistrements qu’elle a déjà écrits sont conservés tels quels et rien n’est supprimé. Pour bifurquer ce projet, prévisualisez une nouvelle bifurcation depuis un point de contrôle, réglez ce qu’elle indique, puis créez-la."}}


def preview_html(lang, pv) -> str:
    cl = pv["closure"]; pred = pv["predicted_id_map"]
    rows = [[e(kw(r["kind"], lang)), e(f'{r["id"]} v{r["rev"]}'), f'<span data-rule="{e(r["rule"])}">{e(_rule(r["rule"], lang))}</span>', e(pred.get(f'{r["id"]}@{r["rev"]}', "—"))] for r in cl["records"]]
    out = [f'<p>{e(t("sel", lang))}{_frtypo.colon(lang)} {e(t("pinned", lang) if cl["selection_rule"] == "PINNED_AT_CHECKPOINT" else t("legacy", lang))}</p>', K.table(t("ck", lang), ["", t("old", lang), t("rule", lang), t("new", lang)], rows, numeric_from=9)]
    if cl["member_references"]:
        out.append(f'<h3>{e(t("members", lang))}</h3><ul class=c>' + "".join(f'<li>{e(kw(m["kind"], lang))} {e(m["id"])}{(" v" + str(m["rev"])) if m.get("rev") else ""}: {e(_rule(m["rule"], lang))}</li>' for m in cl["member_references"]) + "</ul>")
    if cl["source_documents"]:
        out.append(f'<h3>{e(t("docs", lang))}</h3><ul class=c>' + "".join(f'<li><code>{e(d["sha256"][:16])}…</code></li>' for d in cl["source_documents"]) + "</ul>")
    if cl["unresolved"]:
        out.append(f'<h3 data-fork="unresolved">{e(t("unres", lang))}</h3><ul class=c>' + "".join(f'<li>{e(u["id"])} v{u["rev"]}</li>' for u in cl["unresolved"]) + "</ul>")
    if cl["refused"]:
        out.append(f'<h3 data-fork="refused">{e(t("refused_h", lang))}</h3><ul class=c>' + "".join(f'<li>{e(kw(u.get("kind") or "", lang))} {e(u["id"])}{chr(0xa0) if lang == "fr" else ""}: {e(_rule(u["rule"], lang))}</li>' for u in cl["refused"]) + "</ul>")
    out.append(f'<details><summary>{e(t("tech", lang))}</summary><pre style="white-space:pre-wrap">{e(json.dumps({"state": cl["state"], "selection_rule": cl["selection_rule"], "closure_digest": cl["closure_digest"], "registry": cl["registry"]}, indent=1))}</pre></details>')
    return "".join(out)


def v_fork(desk, lang, q, csrf, flash=None):
    rec = V._pid(desk, q); pid = rec["id"]; st = R.ResearchStore(desk.root)
    out = [f'<h1>{e(t("h", lang))}</h1><p>{e(t("lead", lang))}</p>', V._isolated_note(desk, lang)]
    done = q1(q, "done")
    if done:
        s = PF.status(desk, done)
        if s["state"] == "COMPLETE":
            txr = [r for r in st.records("FORK_TXN") if r["body"].get("txn") == done]; last = st.history(txr[0]["id"])[-1]["body"]
            v = PF.verify(desk, {"project": last["project"], "id_map": last["id_map"]})
            rows = [[e(f'{r["old"]} → {r["new"]}'), e(kw(r["kind"], lang)), e(t("yes", lang) if r["projection_equal"] else t("no", lang)), e(t("yes", lang) if r["provenance_ok"] else t("no", lang)), e(t("yes", lang) if r["references_rewritten"] else t("no", lang))] for r in v["rows"]]
            out.append(f'<section data-fork-done="{e(v["state"])}"><h2>{e(t("done", lang))}</h2><p>{V.a("/project", lang, t("open", lang), pid=last["project"])}</p>' + K.table(t("verify", lang), [t("old", lang), "", t("proj_eq", lang), t("prov", lang), t("refs", lang)], rows, numeric_from=9) + "</section>")
    inc = [r for r in st.current("FORK_TXN") if r["body"]["state"] != "COMPLETE" and r["body"]["checkpoint"]["id"] in {c["id"] for c in rec["body"].get("checkpoints") or []}]
    if inc:
        items = []
        for r in inc:
            s = PF.status(desk, r["body"]["txn"]); ckr = st.get(r["body"]["checkpoint"]["id"], r["body"]["checkpoint"]["rev"])
            proj = next((p for p in P.current(desk) if (p["body"].get("forked_from") or {}).get("txn") == r["body"]["txn"]), None)
            lat = None if proj else next((p for p in P.later_projects(desk) if isinstance(p["body"].get("forked_from"), dict) and p["body"]["forked_from"].get("txn") == r["body"]["txn"]), None)
            if lat is not None:                                                  # R03-40 wc: the fork's project was saved by a later build: named, no retry
                sch = lat["body"].get("schema"); fr_ = lang == "fr"               # form (its name and members are not read; no empty-name post)
                msg = (f"le projet de cette bifurcation ({lat['id']} r{lat['revision']}) est enregistré au format {sch}, une version plus récente que celle que cette version lit (yuclaw.research-project/1). Cette bifurcation ne peut pas être reprise ici et rien n’a été écrit. Reprenez-la avec la version de YUCLAW qui a enregistré ce projet, ou une plus récente."
                       if fr_ else f"the project of this fork ({lat['id']} r{lat['revision']}) is saved as {sch}, a later version than this build reads (yuclaw.research-project/1). This fork cannot be resumed here and nothing was written. Resume it with the version of YUCLAW that saved that project, or a later one.")
                items.append(f'<li data-incomplete="{e(r["body"]["txn"])}" data-fork-project-state="UNSUPPORTED_VERSION">{e(r["body"]["txn"])} — {e(msg)}</li>'); continue
            name = proj["name"] if proj else ""
            if s["state"] == "INCOMPLETE_NOT_RESUMABLE":                         # R03-42 wb (IR41-S3-05): no 'complete' button that can only be refused
                why = (f"{chr(0xa0)}; " if lang == "fr" else "; ").join(f'{kw(u.get("kind") or "", lang)} {u["id"]} v{u["rev"]}{chr(0xa0) if lang == "fr" else ""}: {_rule(u["rule"], lang)}' for u in s.get("refused") or [])
                items.append(f'<li data-incomplete="{e(r["body"]["txn"])}" data-fork-resumable="false">{e(r["body"]["txn"])} — {s.get("copies_written", 0)}/{s.get("copies_planned", 0)} — '
                             f'{e(NOT_RESUMABLE[lang_(lang)][s["reason"]])}{(" " + e(why)) if why else ""} {e(NOT_RESUMABLE[lang_(lang)]["kept"])}</li>'); continue
            items.append(f'<li data-incomplete="{e(r["body"]["txn"])}" data-fork-resumable="true">{e(r["body"]["txn"])} — {s.get("copies_written", 0)}/{s.get("copies_planned", 0)}'
                         + f'<form method="post" action="{e(K.href("/project/fork/save", lang, {}))}">{V.hid("csrf", csrf)}{V.hid("pid", pid)}{V.hid("ck", ckr["id"])}{V.hid("ckrev", str(ckr["revision"]))}{V.hid("name", name)}{V.hid("token", "retry")}<button>{e(t("complete_it", lang))}</button></form></li>')
        out.append(f'<section><h2>{e(t("incomplete", lang))}</h2><ul class=c>{"".join(items)}</ul></section>')
    cks = rec["body"].get("checkpoints") or []
    if not cks:
        out.append(f'<p>{e(t("none_ck", lang))}</p>')
        return shell(lang, "".join(out) + f'<p>{V.a("/project", lang, t("back", lang), pid=pid)}</p>', q, flash=flash)
    sel = q1(q, "ck") or cks[-1]["id"]; name = q1(q, "name") or f'{rec["name"]} (fork)'
    opts = "".join(f'<option value="{K.esc_exact(c["id"])}"{" selected" if c["id"] == sel else ""}>{e(c["id"])} v{c["rev"]} — {e(c.get("note") or "")}</option>' for c in cks)
    # R03-48 wj (R0348-WJ-FORKNAME-01): the typed name of the new project travelled in the GET address of the preview; the preview form
    # now posts (POST /project/fork/preview re-renders this page; nothing is written until "Create the fork")
    out.append(V.fm("/project/fork/preview", lang, V.hid("pid", pid) + V.hid("go", "1") + f'<label>{e(t("ck", lang))}<select name="ck">{opts}</select></label><label>{e(t("name", lang))}<input name="name" value="{K.esc_exact(name)}"></label>', csrf, button=t("preview", lang)))
    if q1(q, "go"):
        c = next(c for c in cks if c["id"] == sel); ck = st.get(c["id"], c["rev"]); pv = PF.preview(desk, ck, name=name)
        save = ""
        if pv["closure"]["state"] == "READY":
            save = f'<form method="post" action="{e(K.href("/project/fork/save", lang, {}))}">{V.hid("csrf", csrf)}{V.hid("pid", pid)}{V.hid("ck", ck["id"])}{V.hid("ckrev", str(ck["revision"]))}{V.hid("name", name)}{V.hid("token", pv["token"])}<button>{e(t("save", lang))}</button> {V.a("/project/fork", lang, t("cancel", lang), pid=pid)}</form>'
        out.append(f'<section data-fork-state="{e(pv["closure"]["state"])}">{preview_html(lang, pv)}{save}</section>')
    return shell(lang, "".join(out) + f'<p>{V.a("/project", lang, t("back", lang), pid=pid)}</p>', q, flash=flash)


def post(desk, path, form, multi, lang, csrf):
    st = R.ResearchStore(desk.root); pq = {k: [v] for k, v in form.items() if k != "csrf"}
    try:
        rec = P.get(desk, form["pid"]); pid = rec["id"]
        if path == "/project/fork/preview":                                    # R03-48 wj (R0348-WJ-FORKNAME-01): the preview, read only
            pq["go"] = ["1"]
            return ("html", 200, v_fork(desk, lang, pq, csrf))
        if path == "/project/fork/save":
            ck = st.get(form["ck"], int(form["ckrev"]))
            if ck["body"]["project"] != pid:
                raise DeltaRefusal("FORK_INPUT", "this checkpoint belongs to another project")
            res = PF.fork(desk, ck, name=form.get("name") or f'{rec["name"]} (fork)', token=form.get("token", ""))
            return ("redirect", K.href("/project/fork", lang, {"pid": pid, "done": res["txn"]}))
        return ("html", 404, b"not found")
    except (DeltaRefusal, ValueError, KeyError) as exc:
        from v9.delta import web as _web
        if _web._stored_fault(exc, form):                                       # R03-39 W02: a damaged stored file, not the user's input
            raise
        msg = refusal(exc, lang) if isinstance(exc, DeltaRefusal) else ("Saisie invalide\u00a0: " if lang == "fr" else "Invalid input: ") + str(exc)
        pq["go"] = ["1"]
        try:
            return ("html", 409, v_fork(desk, lang, pq, csrf, flash=msg))
        except (DeltaRefusal, ValueError, KeyError):
            return ("html", 409, V.shell(lang, "YUCLAW", f'<p class="flash" role="alert">{e(msg)}</p>', {}))

from v9.delta import frtypo as _frtypo  # noqa: E402  (R03-43 xl)
