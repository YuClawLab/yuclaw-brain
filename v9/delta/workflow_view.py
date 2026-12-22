"""R03-37 W07: where a project stands, from dated sources to a package. Reads saved records only; it links nothing the product does not link itself,
and it states the transitions that do not exist (an annual question is not a payment-date test; a scenario is not part of the project's package)."""
from __future__ import annotations

from v9.delta import content_review as CR, dated_evidence as DE, desk as K, fplan as F, project_view as V, research as R, thesis as T, thesis_view as TV, workspace as w
from v9.delta.contracts import DeltaRefusal

X = {"en": {"h": "From source to package", "lead": "What this project holds at each step, with the unit and calculation contract used. Open a step to work on it.", "step": "Step", "now": "What is saved", "basis": "Unit and contract", "next": "Open",
            "s1": "1. Dated sources", "s2": "2. Question", "s3": "3. What must change", "s4": "4. Company scenarios", "s5": "5. Dated funding plan", "s6": "6. Workbook and its return", "s7": "7. Content review", "s8": "8. Package and replay",
            "none": "nothing saved yet", "docs": "{n} documents", "events": "{n} dated events, {u} without an evidenced outcome", "newer": "a newer version exists (v{v}); this project keeps v{p}", "inv": "{n} drafts made by a search from these questions", "legacy": "earlier contract: save a new version to search",
            "scn": "{n} saved for {e}", "conv": "scales converted", "plans": "{n} plans", "claim": {"LISTED_OBLIGATIONS_COVERED": "every listed payment is made when due", "NOT_SHOWN": "not every listed payment is shown as made"}, "exp": "{n} exported, {c} returned and used", "ret": "{n} plan drafts made from a returned workbook",
            "dec": "{n} items, {d} decided on the current text", "pk": "Package of this project", "rcv": "Check a received package", "open": "Open", "gaps": "What these steps do not connect",
            "g1": "A question tests cash at period ends. It does not show that a payment is met on its date; the funding plan does that, for the items listed in it.", "g2": "A funding plan does not take its amounts from a question or a scenario. Each amount in it is an assumption or a cited source, as shown on the plan.",
            "g3": "Company scenarios belong to the company, not to this project, and are not in its package. Each saved scenario has its own package.", "g4": "A returned workbook becomes a new draft plan only after you save it; nothing is accepted by returning a file."},
     "fr": {"h": "De la source au dossier transmis", "lead": "Ce que ce projet contient à chaque étape, avec l’unité et le contrat de calcul utilisés. Ouvrez une étape pour y travailler.", "step": "Étape", "now": "Ce qui est enregistré", "basis": "Unité et contrat", "next": "Ouvrir",
            "s1": "1. Sources datées", "s2": "2. Question", "s3": "3. Ce qui doit changer", "s4": "4. Scénarios de la société", "s5": "5. Plan de financement daté", "s6": "6. Classeur et son retour", "s7": "7. Revue du contenu", "s8": "8. Dossier et recalcul",
            "none": "rien d’enregistré", "docs": "{n} documents", "events": "{n} événements datés, dont {u} sans issue démontrée", "newer": "une version plus récente existe (v{v}) ; ce projet garde la v{p}", "inv": "{n} brouillons issus d’une recherche à partir de ces questions", "legacy": "ancien contrat : enregistrez une nouvelle version pour chercher",
            "scn": "{n} enregistrés pour {e}", "conv": "échelles converties", "plans": "{n} plans", "claim": {"LISTED_OBLIGATIONS_COVERED": "chaque paiement listé est effectué à l’échéance", "NOT_SHOWN": "tous les paiements listés ne sont pas démontrés comme effectués"}, "exp": "{n} exportés, {c} retournés et utilisés", "ret": "{n} brouillons de plan issus d’un classeur retourné",
            "dec": "{n} éléments, {d} décidés sur le texte actuel", "pk": "Dossier de ce projet", "rcv": "Vérifier un dossier reçu", "open": "Ouvrir", "gaps": "Ce que ces étapes ne relient pas",
            "g1": "Une question teste la trésorerie en fin de période. Elle ne démontre pas qu’un paiement est effectué à sa date ; le plan de financement le fait, pour les éléments qu’il contient.", "g2": "Un plan de financement ne reprend pas ses montants d’une question ou d’un scénario. Chaque montant est une hypothèse ou une source citée, comme indiqué sur le plan.",
            "g3": "Les scénarios appartiennent à la société, pas à ce projet, et ne sont pas dans son dossier. Chaque scénario enregistré a son propre dossier.", "g4": "Un classeur retourné ne devient un nouveau brouillon de plan qu’après votre enregistrement ; retourner un fichier n’accepte rien."}}
e = K.esc


def steps(desk, rec: dict) -> list:
    """[{id, facts: [(key, values)], basis: [text], links: [(path, params)]}] from saved records; computes no new financial result except each plan's own run."""
    pid = rec["id"]; st = R.ResearchStore(desk.root); ts = TV.store_for(desk); out = []; qs = []; ents = []
    notes = [r["body"]["result"] for r in st.current("NOTE") if r["body"].get("project") == pid and r["body"].get("schema") == DE.SCHEMA and r["body"].get("type") == "EVENT"]
    un = sum(1 for x in notes if ((x["at_cutoff"] or x["all_documents"]).get("outcome") or "") != "OBSERVED")
    docs = V._project_docs(desk, rec); out.append({"id": "s1", "facts": ([("docs", {"n": len(docs)})] if docs else []) + ([("events", {"n": len(notes), "u": un})] if notes else []), "basis": [], "links": [("/project/sources", {"pid": pid}), ("/project/events", {"pid": pid})]})
    s2 = {"id": "s2", "facts": [], "basis": [], "links": []}
    for m in rec["body"]["members"]:
        if m["kind"] != "QUESTION":
            continue
        try:
            r = ts.get(m["id"], int(m["rev"]) if m.get("rev") else None); last = ts.get(m["id"]); case = ts.case(r["spec"]["case"]["digest"]); ev = T.evaluate(r["spec"], case, T.engine_assumptions(r["spec"]))
        except (DeltaRefusal, ValueError):
            continue
        qs.append(r); ents += [r["spec"]["entity"]] if r["spec"]["entity"] not in ents else []
        s2["facts"].append(("question", {"id": m["id"], "v": r["version"], "status": ev["status"]})); s2["basis"].append(f'{case.get("unit")} · {r["spec"]["schema"].replace("yuclaw.thesis.", "")}'); s2["links"].append(("/thesis", {"company": r["spec"]["entity"], "tid": m["id"], "v": r["version"]}))
        if last["version"] != r["version"]:
            s2["facts"].append(("newer", {"v": last["version"], "p": r["version"]}))
    if not qs:                                                                     # R03-43 xd (R0343-XD-QLINK-01): the step had no way in
        s2["links"].append(("/question", {"pid": pid, "back": "/project?pid=" + pid}))
    out.append(s2); ids = {(r["thesis_id"], r["version"]) for r in qs}
    drafts = [i for i in ts.ids() if i.startswith("Q-") for r in [ts.get(i)] if (r["spec"].get("inverse_witness") or {}).get("source", {}).get("thesis_id") in {a for a, _b in ids}]
    full = [r for r in qs if T.spec_full(r["spec"])]
    out.append({"id": "s3", "facts": ([("inv", {"n": len(drafts)})] if drafts else []) + ([("legacy", {})] if qs and not full else []), "basis": [], "links": [("/question/inverse", {"tid": r["thesis_id"], "v": r["version"]}) for r in full]})
    s4 = {"id": "s4", "facts": [], "basis": [], "links": []}
    for t in ents:
        try:
            case = desk.case(t)
        except DeltaRefusal:
            case = None
        if case is None:
            continue
        sv = desk.store.latest(case["entity"]); s4["links"].append(("/workspace", {"company": t})); s4["facts"] += [("scn", {"n": len(sv), "e": t})] if sv else []
        s4["basis"].append(f'{case.get("unit")} · {sorted({r["schema"].replace("yuclaw.delta.", "") for r in sv}) or ""}'.replace("[", "").replace("]", "").replace("'", "") + (" · conv" if any(r["schema"] == w.SCENARIO_SCHEMA_TYPED for r in sv) else ""))
    out.append(s4); plans = [r for r in st.current("FUNDING_PLAN") if r["body"].get("project") == pid]; s5 = {"id": "s5", "facts": [("plans", {"n": len(plans)})] if plans else [], "basis": [], "links": [("/project/funding", {"pid": pid})]}
    for r in plans[-4:]:
        try:
            b = F.plan_body(r); s5["facts"].append(("plan", {"name": r["name"], "v": r["revision"], "claim": F.run(b)["claim"]["state"]})); s5["basis"].append(f'{b["money_unit"]} · {b.get("semantics", "").replace("yuclaw.", "")}')
        except (DeltaRefusal, KeyError):
            continue
    out.append(s5); ex = [r for r in st.current("FUNDING_EXPORT") if r["body"].get("project") == pid]; ret = [r for r in plans if (r["body"].get("derived_from") or {}).get("workbook_return")]
    out.append({"id": "s6", "facts": ([("exp", {"n": len(ex), "c": sum(1 for r in ex if r["body"]["state"] == "CONSUMED")})] if ex else []) + ([("ret", {"n": len(ret)})] if ret else []), "basis": sorted({r["body"].get("template", "").replace("yuclaw.", "") for r in ex if r["body"].get("template")}), "links": [("/project/wbfund", {"pid": pid}), ("/project/workbook", {"pid": pid})]})
    its = CR.items(desk, pid); dec = sum(1 for r in its if CR.state(desk, r)["state"] not in (CR.PENDING, CR.REVIEW_AGAIN))
    out.append({"id": "s7", "facts": [("dec", {"n": len(its), "d": dec})] if its else [], "basis": [], "links": [("/project/content", {"pid": pid})]})
    out.append({"id": "s8", "facts": [("pk", {}), ("rcv", {})], "basis": [], "links": [("/project/package", {"pid": pid}), ("/project/received", {})]})
    return out


LN = {"/question": ("Ask a question", "Poser une question"), "/project/sources": ("Sources", "Sources"), "/project/events": ("Dated events", "Événements datés"), "/thesis": ("Question", "Question"), "/question/inverse": ("What must change", "Ce qui doit changer"), "/workspace": ("Scenarios", "Scénarios"), "/project/funding": ("Funding plans", "Plans de financement"),
      "/project/wbfund": ("Funding workbook", "Classeur de financement"), "/project/workbook": ("Calendar workbook", "Classeur du calendrier"), "/project/content": ("Content review", "Revue du contenu"), "/project/package": ("Package", "Dossier"), "/project/received": ("Received packages", "Dossiers reçus")}


def section(desk, lang, rec) -> str:
    x = X["fr" if lang == "fr" else "en"]; rows = []
    words = {"HOLDS": TV.x("HOLDS", lang), "FAILS": TV.x("FAILS", lang), "UNRESOLVED": TV.x("UNRESOLVED", lang)}

    def fact(k, v):
        if k == "question":
            return f'{v["id"]} v{v["v"]}: {words[v["status"]]}'
        if k == "plan":
            return f'{v["name"]} v{v["v"]}: {x["claim"].get(v["claim"], v["claim"])}'
        return x[k].format(**v)
    for s in steps(desk, rec):
        links = " · ".join(f'<a href="{e(K.href(p, lang, q))}">{e(LN[p][lang == "fr"])}{e(" " + (q.get("tid") or q.get("company") or "") if p in ("/workspace", "/thesis", "/question/inverse") else "")}</a>' for p, q in s["links"])
        rows.append([f'<span data-step="{s["id"]}">{e(x[s["id"]])}</span>', "<br>".join(e(fact(k, v)) for k, v in s["facts"]) or f'<span class="mut">{e(x["none"])}</span>', "<br>".join(e(b.replace(" · conv", " · " + x["conv"])) for b in s["basis"]), links])
    return (f'<section data-workflow="1"><h2>{e(x["h"])}</h2><p class="mut">{e(x["lead"])}</p>' + K.table(x["h"], [x["step"], x["now"], x["basis"], x["next"]], rows, numeric_from=9)
            + f'<details><summary>{e(x["gaps"])}</summary><ul class="c">' + "".join(f'<li data-gap="{k}">{e(x[k])}</li>' for k in ("g1", "g2", "g3", "g4")) + "</ul></details></section>")

# R03-43 xl: French typography (’ and U+00A0 before ; : ! ?) of this module's French display tables; keys, codes and stored records unchanged
from v9.delta import frtypo as _frtypo  # noqa: E402
_frtypo.fr_tables(X)
