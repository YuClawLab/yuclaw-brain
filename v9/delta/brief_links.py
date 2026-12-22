"""Connected records of a research brief (V10 R03-27 W05 d). Read-only and computed from what this desk stores; it is NOT part of the
pinned brief (its claims, digest and replay are unchanged) and it adds no sentence that is not a stored or recomputed value.

From one thesis version it follows the typed links the product already records:
  question -> citation-context associations (body.question.tid) -> funding plans whose items cite them (context_ref)
  -> each plan's dated result (first obligation not paid when due, or listed obligations covered) recomputed now;
  -> saved bounded runs on those plans (SENSITIVITY: tested / total, impossible combinations, untested) with a link to their witnesses;
  -> drafts derived from those plans: tested recovery witnesses (derived_from.recovery_witness) and bounded inverses (derived_from.inverse);
  -> saved source requests of the question (SOURCE_REQUEST.question_id);
  -> competing interpretations: prepared or recorded correction proposals for the thesis or the base it was authored from, with their
     computed classification and the owner's choice shown as pending (never adopted here).
Nothing is ranked, accepted or adopted. EN/FR words; values unchanged between languages."""
from __future__ import annotations

from v9.delta import desk as K, fplan as F, research as R
from v9.delta.contracts import DeltaRefusal

W = {"en": {"h": "Connected records (live from this desk; not part of the pinned brief)", "lead": "Each line follows a stored link from this question. Results are recomputed now; nothing here is reviewed, ranked or adopted.",
            "plans": "Dated cash constraint (funding plans citing this question's evidence)", "first": "first obligation not paid when due", "covered": "listed obligations paid when due in every tested scenario",
            "runs": "Bounded counterexample search (saved runs)", "tested": "tested", "of": "of", "excl": "impossible (excluded)", "unt": "not tested", "witness": "witnesses",
            "rec": "Tested recovery and bounded inverse (drafts derived from these plans)", "set": "smallest tested set", "inv": "first sufficient value in the searched range", "invl": "smallest sufficient value among the listed values", "after": "after",
            "req": "Saved source requests", "comp": "Competing interpretations (proposals; owner choice pending)", "pending": "owner choice: pending — nothing adopted", "fields": "financial fields differ",
            "none": "none recorded", "unpaid": "unpaid", "paid": "paid", "briefs": "Saved plan briefs (each recomputed on the plan version it was saved on)",
            "cur": "current version", "earlier": "earlier version", "unavail": "the plan version it was saved on is not available in this desk"},
     "fr": {"h": "Enregistrements liés (en direct de ce bureau ; hors de la note épinglée)", "lead": "Chaque ligne suit un lien enregistré depuis cette question. Les résultats sont recalculés maintenant ; rien ici n'est revu, classé ni adopté.",
            "plans": "Contrainte de trésorerie datée (plans de financement citant les éléments de cette question)", "first": "première obligation non payée à l'échéance", "covered": "obligations listées payées à l'échéance dans chaque scénario testé",
            "runs": "Recherche bornée de contre-exemple (passages enregistrés)", "tested": "testées", "of": "sur", "excl": "impossibles (exclues)", "unt": "non testées", "witness": "témoins",
            "rec": "Rétablissement testé et inverse borné (brouillons dérivés de ces plans)", "set": "plus petit ensemble testé", "inv": "première valeur suffisante dans l'intervalle cherché", "invl": "plus petite valeur suffisante parmi les valeurs listées", "after": "après",
            "req": "Demandes de source enregistrées", "comp": "Interprétations concurrentes (propositions ; choix du propriétaire en attente)", "pending": "choix du propriétaire : en attente — rien n'est adopté", "fields": "champs financiers différents",
            "none": "aucun enregistré", "unpaid": "non payé", "paid": "payé", "briefs": "Notes de plan enregistrées (chacune recalculée sur la version du plan où elle a été enregistrée)",
            "cur": "version actuelle", "earlier": "version antérieure", "unavail": "la version du plan utilisée n'est pas disponible dans ce bureau"}}


def w_(k, lang):
    return W["fr" if lang == "fr" else "en"][k]


def _first_unpaid(plan_body):
    res = F.run(plan_body); s0 = res["scenarios"][0]["outcomes"] if res.get("scenarios") else {}
    obs = sorted(s0.get("obligations") or [], key=lambda o: (o.get("date") or "", o["id"]))
    first = next((o for o in obs if o.get("state") != "PAID" and o.get("unpaid") not in (None, "0")), None)
    return res, first


def collect(desk, tid: str, base_tid: str | None = None) -> dict:
    st = R.ResearchStore(desk.root)
    ctx = {r["id"] for r in st.current("CITATION_CONTEXT") if ((r["body"].get("question") or {}).get("tid")) == tid}
    plans = []
    for r in st.current("FUNDING_PLAN"):
        b = F.plan_body(r); refs = {(x.get("context_ref") or {}).get("id") for c in ("obligations", "receipts", "actions", "transfers") for x in b.get(c) or [] if isinstance(x, dict)}
        if ctx & refs:
            res, first = _first_unpaid(b)
            plans.append({"id": r["id"], "revision": r["revision"], "name": r["name"], "project": b.get("project"), "claim": res["claim"]["state"], "first_unpaid": first and {k: first.get(k) for k in ("id", "date", "due", "paid", "unpaid")}})
    pids = {p["id"] for p in plans}
    latest = {p["id"]: p["revision"] for p in plans}

    def pinned(pid_, rev_):                                                  # R03-28 W01 c: the result of the exact version a record was saved on
        try:
            pr = st.get(pid_, int(rev_))
        except (DeltaRefusal, TypeError, ValueError):
            return {"available": False}
        _r, f_ = _first_unpaid(F.plan_body(pr))
        return {"available": True, "first_unpaid": f_ and {k: f_.get(k) for k in ("id", "date", "due", "paid", "unpaid")}, "current": latest.get(pid_) == pr["revision"]}
    runs = [{"id": r["id"], "plan": r["body"]["plan"], "total": r["body"].get("total"), "tested": len(r["body"].get("tested") or []), "excluded": len(r["body"].get("excluded") or []), "untested": len(r["body"].get("untested") or []), "project": r["body"].get("project"),
             "pinned": pinned(r["body"]["plan"]["id"], r["body"]["plan"]["revision"])}
            for r in st.current("SENSITIVITY") if (r["body"].get("plan") or {}).get("id") in pids]
    briefs = [{"id": r["id"], "plan": {"id": r["body"]["plan"]["id"], "revision": r["body"]["plan"]["rev"]}, "project": r["body"].get("project"), "pinned": pinned(r["body"]["plan"]["id"], r["body"]["plan"]["rev"])}
              for r in st.current("NOTE") if r["body"].get("schema") == "yuclaw.funding-brief/1" and (r["body"].get("plan") or {}).get("id") in pids]
    derived = []
    for r in st.current("FUNDING_PLAN"):
        b = F.plan_body(r); d = b.get("derived_from") or {}
        if (d.get("from_record") or {}).get("id") in pids and (d.get("recovery_witness") or d.get("inverse")):
            res, first = _first_unpaid(b)
            derived.append({"id": r["id"], "revision": r["revision"], "kind": "RECOVERY_WITNESS" if d.get("recovery_witness") else "INVERSE", "from": d["from_record"], "selected": d.get("selected"), "threshold": d.get("threshold"),
                            "domain": d.get("domain"), "cap": d.get("cap"), "claim": res["claim"]["state"], "first_unpaid": first and {k: first.get(k) for k in ("id", "date", "unpaid")}, "project": b.get("project")})
    reqs = [{"id": r["id"], "metric": r["body"].get("metric"), "period": r["body"].get("period"), "project": r["body"].get("project")} for r in st.current("SOURCE_REQUEST") if str(r["body"].get("question_id") or "").rsplit(".v", 1)[0] == tid]
    comp = []
    try:
        from v9.delta import correction_view as CV, corrections as CO
        for doc in CO.prepared(desk):
            if doc.get("thesis_id") in {tid, base_tid}:
                try:
                    body = CV._load_prepared(desk, doc)
                    comp.append({"id": CV._pid(doc), "thesis": doc["thesis_id"], "classification": (body.get("classification") or {}).get("label"), "financial_fields": len(body.get("financial_changes") or []), "reason": doc.get("reason")})
                except Exception as exc:                                                     # a proposal that cannot be recomputed is listed, not hidden
                    comp.append({"id": CV._pid(doc), "thesis": doc.get("thesis_id"), "classification": "NOT_RECOMPUTED", "reason": f"{type(exc).__name__}"})
    except ImportError:
        pass
    return {"thesis": tid, "base": base_tid, "contexts": sorted(ctx), "plans": plans, "runs": runs, "briefs": briefs, "derived": derived, "requests": reqs, "competing": comp}


def html(desk, tid: str, version: int, lang: str, base_tid: str | None = None) -> str:
    e = K.esc; c = collect(desk, tid, base_tid); h = lambda path, **p: e(K.href(path, lang, p)); cl = " :" if lang == "fr" else ":"
    if not (c["plans"] or c["competing"] or c["requests"]):
        return ""
    o = [f'<section data-connected="{e(tid)}"><h2>{e(w_("h", lang))}</h2><p class="mut">{e(w_("lead", lang))}</p>']
    li = []
    for p in c["plans"]:
        f_ = p["first_unpaid"]
        res = (f'{e(w_("first", lang))}{cl} <span data-plan-first="{e(f_["id"])}@{e(f_.get("date") or "")}:{e(str(f_.get("unpaid")))}">{e(f_["id"])} — {e(f_.get("date") or "")} — {e(w_("unpaid", lang))} {e(K.num(str(f_.get("unpaid")), lang))}</span>'
               if f_ else f'<span data-plan-first="">{e(w_("covered", lang))}</span>')
        li.append(f'<li data-connected-plan="{e(p["id"])}@{p["revision"]}"><a href="{h("/project/funding", pid=p["project"] or "", plan=p["id"], rev=str(p["revision"]))}">{e(p["id"])} v{p["revision"]}</a> {e(p["name"])}{cl} {res}</li>')
    o.append(f'<h3>{e(w_("plans", lang))}</h3><ul class=c>{"".join(li) or "<li>" + e(w_("none", lang)) + "</li>"}</ul>')
    def pin_txt(pn):
        if not pn.get("available"):
            return f' · <span data-pinned-result="UNAVAILABLE">{e(w_("unavail", lang))}</span>'
        f_ = pn.get("first_unpaid"); ver = f' <small data-pinned-current="{"1" if pn.get("current") else "0"}">({e(w_("cur" if pn.get("current") else "earlier", lang))})</small>'
        return ver + (f' · {e(w_("first", lang))}{cl} <span data-pinned-result="{e(f_["id"])}@{e(f_.get("date") or "")}:{e(str(f_.get("unpaid")))}">{e(f_["id"])} — {e(f_.get("date") or "")} — {e(w_("unpaid", lang))} {e(K.num(str(f_.get("unpaid")), lang))}</span>'
                      if f_ else f' · <span data-pinned-result="">{e(w_("covered", lang))}</span>')
    li = [f'<li data-connected-run="{e(r["id"])}" data-connected-run-plan="{e(r["plan"]["id"])}@{r["plan"]["revision"]}"><a href="{h("/project/sensitivity", pid=r["project"] or "", plan=r["plan"]["id"], run=r["id"])}">{e(r["id"])}</a> ({e(r["plan"]["id"])} v{r["plan"]["revision"]}): '
          f'{r["tested"] - r["excluded"]} {e(w_("tested", lang))} · {r["excluded"]} {e(w_("excl", lang))} · {r["untested"]} {e(w_("unt", lang))} {e(w_("of", lang))} {r["total"]}{pin_txt(r["pinned"])}</li>' for r in c["runs"]]
    o.append(f'<h3>{e(w_("runs", lang))}</h3><ul class=c>{"".join(li) or "<li>" + e(w_("none", lang)) + "</li>"}</ul>')
    if c.get("briefs"):
        li = [f'<li data-connected-brief="{e(b_["id"])}" data-connected-brief-plan="{e(b_["plan"]["id"])}@{b_["plan"]["revision"]}"><a href="{h("/project/funding", pid=b_["project"] or "", plan=b_["plan"]["id"], rev=str(b_["plan"]["revision"]), fpm="brief")}">{e(b_["id"])}</a> '
              f'({e(b_["plan"]["id"])} v{b_["plan"]["revision"]}){pin_txt(b_["pinned"])}</li>' for b_ in c["briefs"]]
        o.append(f'<h3>{e(w_("briefs", lang))}</h3><ul class=c>{"".join(li)}</ul>')
    li = []
    for d in c["derived"]:
        dm = d.get("domain") or {}
        what = (f'{e(w_("set", lang))}{cl} {e(", ".join(d.get("selected") or []))}' if d["kind"] == "RECOVERY_WITNESS"
                else (f'<span data-connected-list="{e(";".join(str(x) for x in dm.get("values") or []))}">{e(w_("invl", lang))} [{e((" ; " if lang == "fr" else ", ").join(str(x) for x in dm.get("values") or []))}], cap {e(str(d.get("cap")))}{cl} {e(str(d.get("threshold")))}</span>'
                      if dm.get("kind") == "LIST" else f'{e(w_("inv", lang))} [{e(str(dm.get("lower")))}, {e(str(dm.get("upper")))}], cap {e(str(d.get("cap")))}{cl} {e(str(d.get("threshold")))}'))
        aft = (f'{e(w_("first", lang))} {e(d["first_unpaid"]["id"])} {e(w_("unpaid", lang))} {e(K.num(str(d["first_unpaid"]["unpaid"]), lang))}' if d["first_unpaid"] else e(w_("covered", lang)))
        li.append(f'<li data-connected-derived="{e(d["kind"])}:{e(d["id"])}"><a href="{h("/project/funding", pid=d["project"] or "", plan=d["id"], rev=str(d["revision"]))}">{e(d["id"])} v{d["revision"]}</a> ← {e(d["from"]["id"])} v{d["from"]["revision"]}{cl} {what}; {e(w_("after", lang))}{cl} {aft}</li>')
    o.append(f'<h3>{e(w_("rec", lang))}</h3><ul class=c>{"".join(li) or "<li>" + e(w_("none", lang)) + "</li>"}</ul>')
    li = [f'<li data-connected-request="{e(r["id"])}">{e(r["id"])}{cl} {e(r.get("metric") or "")} · {e(r.get("period") or "")}</li>' for r in c["requests"]]
    o.append(f'<h3>{e(w_("req", lang))}</h3><ul class=c>{"".join(li) or "<li>" + e(w_("none", lang)) + "</li>"}</ul>')
    li = [f'<li data-connected-competing="{e(x_["id"])}"><a href="{h("/review/correction", id=x_["id"])}">{e(x_["id"])}</a> ({e(x_["thesis"])}): <span data-classification="{e(str(x_.get("classification")))}">{e(str(x_.get("classification")))}</span>'
          + (f' · {x_["financial_fields"]} {e(w_("fields", lang))}' if x_.get("financial_fields") is not None else "") + f' · {e(w_("pending", lang))}</li>' for x_ in c["competing"]]
    o.append(f'<h3>{e(w_("comp", lang))}</h3><ul class=c>{"".join(li) or "<li>" + e(w_("none", lang)) + "</li>"}</ul></section>')
    return "".join(o)

# R03-43 xl: French typography (’ and U+00A0 before ; : ! ?) of this module's French display tables; keys, codes and stored records unchanged
from v9.delta import frtypo as _frtypo  # noqa: E402
_frtypo.fr_tables(W)
