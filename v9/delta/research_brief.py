"""A deterministic, inspectable research brief (V10 R03-11 W7). Not a generated verdict: every sentence is a CLAIM record built
from a pinned draft field or a computed result, with a mapped source or calculation. There is no prose that is not a claim.

Claim kinds: QUESTION, SOURCE (a value tied to a document location), CALCULATION (an engine result with its input bundle),
INPUT (an assumption or interpretation, labelled as such), LIMIT, UNKNOWN, NEXT_SOURCE. French translates the explanatory words;
quoted passages stay in their original language, marked. Values and result states are the same in both languages.
The owner packet groups pending decisions and source research separately, carries no confirmation, preselects nothing."""
from __future__ import annotations

import json

from v9.delta import authoring as A, cashtrace as CT, priority as P, stress as S, thesis as T, thesis_view as TV, workspace as w
from v9.delta.contracts import DeltaRefusal

SCHEMA = "yuclaw.research-brief/1"
PACKET_SCHEMA = "yuclaw.owner-review-packet/2"


def claim(cid, kind, en, fr, ref=None, value=None) -> dict:
    return {"id": cid, "kind": kind, "en": en, "fr": fr, "ref": ref or {}, "value": value}


def _lab(v, lang="en"):
    return (v.get(lang) or v.get("en")) if isinstance(v, dict) else v


def build(desk, tid: str, version: int | None = None, *, priority_id: str | None = None) -> dict:
    st = TV.store_for(desk); rec = st.get(tid, version); spec, case = rec["spec"], st.case(rec["spec"]["case"]["digest"])
    return compose(spec, case, thesis_id=tid, thesis_version=rec["version"], analysis=_analysis(desk, tid, rec, spec, case, priority_id))


def _analysis(desk, tid, rec, spec, case, pid):
    if pid:
        from v9.delta import research as R
        return R.ResearchStore(desk.root).get(pid)["body"]
    try:
        return P.analyse_thesis(spec, case, thesis_id=tid, version=rec["version"])
    except DeltaRefusal:
        return None


def compose(spec: dict, case: dict, *, thesis_id: str, thesis_version: int, analysis: dict | None = None) -> dict:
    res = T.run_thesis(spec, case); a = T.engine_assumptions(spec); ev = T.evaluate(spec, case, a); sm = S.summary(spec, case, ev, a); trace = CT.trace_engine(spec, case)
    bundle = trace["input_bundle_digest"]; base = res["base"]; claims = []; add = claims.append; unit_en, unit_fr = spec["unit"], TV.unit_label(spec, "fr", page=False)
    cut = str(case.get("information_cutoff") or case.get("as_of") or "")
    calc = {"calculation": "thesis.evaluate", "input_bundle": bundle, "result_digest": ev["result_digest"]}
    add(claim("question", "QUESTION", A.statement(spec, "en"), A.statement(spec, "fr"), {"spec_digest": spec["spec_digest"]}))
    add(claim("cutoff", "SOURCE", f"Information cutoff: {cut}.", f"Date limite d'information : {cut}.", {"case_digest": spec["case"]["digest"], "field": "information_cutoff"}, cut))
    add(claim("policy", "INPUT", "Under the selected assumptions: no new borrowing, equity, rollover or unrestricted release beyond the stated inputs.", "Selon les hypothèses retenues : aucun nouvel emprunt, capital, refinancement ou déblocage au-delà des données indiquées.", {"field": "financing_policy"}, spec["financing_policy"]))
    sword = {"HOLDS": ("holds in the case tested", "tient dans le cas testé"), "FAILS": ("does not hold in the case tested", "ne tient pas dans le cas testé"), "UNRESOLVED": ("is unresolved", "n'est pas résolue")}[base["status"]]
    mar = base.get("binding_margin"); bp = base.get("binding_period")
    if base["status"] == "UNRESOLVED":
        miss = ", ".join(base.get("missing") or [])
        add(claim("result", "CALCULATION", f"Under the selected assumptions the condition {sword[0]}: {miss}.", f"Selon les hypothèses retenues, la condition {sword[1]} : {miss}.", calc, {"status": base["status"], "missing": base.get("missing")}))
    else:
        add(claim("result", "CALCULATION", f"Under the selected assumptions the condition {sword[0]}. Tightest point {bp}: margin {mar} ({unit_en}).", f"Selon les hypothèses retenues, la condition {sword[1]}. Point le plus serré {bp} : marge {mar} ({unit_fr}).", calc, {"status": base["status"], "binding_period": bp, "margin": mar}))
    fu = sm.get("first_failure")
    if fu:
        add(claim("first_unmet", "CALCULATION", f"Earliest unmet point: {fu.get('id') or fu.get('period')}, margin {fu.get('margin')} ({unit_en}). This is an unmet funding requirement under the stated inputs, not a reported negative balance.", f"Premier point non couvert : {fu.get('id') or fu.get('period')}, marge {fu.get('margin')} ({unit_fr}). C'est un besoin de financement non couvert selon les données indiquées, pas un solde négatif publié.", calc, {"id": fu.get("id"), "margin": fu.get("margin")}))
    for c_ in ev.get("checkpoints") or []:                                    # R03-28 W03 d: the dated payment-date trace travels in the brief
        d = c_.get("dated")
        if not d:
            continue
        dcalc = dict(calc, kind="dated_payment_check", plan_digest=d.get("plan_digest"), dated_result_digest=d.get("result_digest"))
        st_ = d["state"]; fu = d.get("first_unpaid")
        sw = {"PAID_WHEN_DUE": ("paid in full when due", "intégralement payé à l'échéance"), "SHORT_WHEN_DUE": ("not paid in full when due", "non intégralement payé à l'échéance"),
              "UNRESOLVED_TIMING": ("unresolved: a receipt date is unknown", "non résolu : la date d'un encaissement est inconnue"), "UNRESOLVED_SAME_DAY_ORDER": ("unresolved: the same-day order is not stated", "non résolu : l'ordre du jour n'est pas indiqué"),
              "UNRESOLVED_INCOMPLETE_ORDERS": ("unresolved: not every edge-consistent order was tested", "non résolu : tous les ordres compatibles n'ont pas été testés"),
              "NOT_RUN": ("not computed", "non calculé")}[st_]
        if st_ == "NOT_RUN":
            add(claim("payment_date", "CALCULATION", f"Payment-date check on {d['due_date']} with dated receipts: not computed ({d.get('reason')}).", f"Contrôle au {d['due_date']} avec encaissements datés : non calculé ({d.get('reason')}).", dcalc, {"state": st_}))
        else:
            fx = (f" First unpaid: {fu['date']}, {fu['amount']}." if fu else ""); ffx = (f" Premier impayé : {fu['date']}, {fu['amount']}." if fu else "")
            add(claim("payment_date", "CALCULATION", f"Payment due {d['due_date']}: {d['due']} due, {d['paid_at_due']} paid on that date, {d['unpaid_at_due']} unpaid then — {sw[0]}.{fx} Cash at the end of the period (dated engine): {d['end_cash']} ({unit_en}); a later receipt does not make the payment on time.",
                      f"Paiement dû le {d['due_date']} : {d['due']} dû, {d['paid_at_due']} payé à cette date, {d['unpaid_at_due']} impayé à cette date — {sw[1]}.{ffx} Trésorerie en fin de période (moteur daté) : {d['end_cash']} ({unit_fr}) ; un encaissement postérieur ne rend pas le paiement ponctuel.",
                      dcalc, {"state": st_, "due": d["due"], "paid_at_due": d["paid_at_due"], "unpaid_at_due": d["unpaid_at_due"], "first_unpaid": fu, "end_cash": d["end_cash"]} | ({"unpaid_range": d["unpaid_range"]} if d.get("unpaid_depends_on_order") else {})))
        od = d.get("order") or {}                                               # R03-29 W01 d: the order, its provenance and what remains open
        nm = {"UNKNOWN": ("not stated (every named order compatible with the stated edges tested)", "non indiqué (chaque ordre nommé compatible avec les ordres indiqués est testé)"), "RECEIPTS_FIRST": ("receipts before the payment", "encaissements avant le paiement"), "PAYMENTS_FIRST": ("the payment before receipts", "le paiement avant les encaissements")}
        pv = lambda x, fr=False: ((f"source {x.get('ref')}" if not fr else f"source {x.get('ref')}") if x.get("basis") == "SOURCE" else (("assumption" if not fr else "hypothèse") + (f": {x['note']}" if (x.get("note") and not fr) else (f" : {x['note']}" if x.get("note") else ""))))
        st0 = od.get("stated") or "UNKNOWN"
        en_ = f"Same-day order on {d['due_date']}: {nm[st0][0]}" + (f" ({pv(od)})" if st0 != "UNKNOWN" else "") + "".join(f"; {x['earlier']} then {x['later']} ({pv(x)})" for x in od.get("edges") or []) + f". Orders tested: {', '.join(od.get('orders_tested') or [])}" + (f"; resolves when {od['resolves_when']}" if od.get("resolves_when") else "") + (f"; unpaid {d['unpaid_range'][0]} to {d['unpaid_range'][1]} depending on the order" if d.get("unpaid_depends_on_order") else "") + "."
        fr_ = f"Ordre du jour au {d['due_date']} : {nm[st0][1]}" + (f" ({pv(od, True)})" if st0 != "UNKNOWN" else "") + "".join(f" ; {x['earlier']} puis {x['later']} ({pv(x, True)})" for x in od.get("edges") or []) + f". Ordres testés : {', '.join(od.get('orders_tested') or [])}" + (" ; se résout quand une source indique l'ordre de règlement du jour" if od.get("resolves_when") else "") + (f" ; impayé de {d['unpaid_range'][0]} à {d['unpaid_range'][1]} selon l'ordre" if d.get("unpaid_depends_on_order") else "") + "."
        if od.get("stated", "UNKNOWN") != "UNKNOWN" or od.get("edges") or d.get("unpaid_depends_on_order") or od.get("untested_edge_consistent"):   # R03-28 briefs without these stay byte-identical
          add(claim("same_day_order", "SOURCE" if any(x.get("basis") == "SOURCE" for x in [od] + list(od.get("edges") or [])) else "INPUT", en_, fr_, {k: od.get(k) for k in ("stated", "basis", "ref", "edges", "orders_tested", "orders_excluded", "untested_edge_consistent")}, st0))
        occ = {"RECEIVED": ("received", "reçu"), "ASSUMED": ("assumed to occur", "supposé se réaliser"), "PLANNED": ("planned, not cash", "prévu, pas de trésorerie"), "CAPACITY": ("capacity, not a receipt", "capacité, pas un encaissement")}
        for r_ in d.get("receipts") or []:
            o_ = occ.get(r_.get("occurrence"), (r_.get("occurrence"), r_.get("occurrence"))); dt_en = r_.get("date") or "date unknown"; dt_fr = r_.get("date") or "date inconnue"
            add(claim(f"input-receipt-{r_['id']}", "SOURCE" if r_.get("origin") == "SOURCE" else "INPUT", f"Dated receipt {r_['id']} ({r_.get('label')}): {r_.get('amount')} on {dt_en} — {o_[0]}; amount from {str(r_.get('origin')).lower()}{' ' + r_['ref'] if r_.get('ref') else ''}; in this check: {r_['status']}.",
                      f"Encaissement daté {r_['id']} ({r_.get('label')}) : {r_.get('amount')} le {dt_fr} — {o_[1]} ; montant tiré de {str(r_.get('origin')).lower()}{' ' + r_['ref'] if r_.get('ref') else ''} ; dans ce contrôle : {r_['status']}.",
                      {k: r_.get(k) for k in ("origin", "ref", "occurrence", "date", "date_status", "note") if r_.get(k)}, r_.get("amount")))
            if r_.get("derived"):                                                 # R03-30 W02 b: the computed input, its two operands and the separate assumption
                dv = r_["derived"]; rp = (dv.get("result") or {}).get("period") or {}
                ops_en = "; ".join(f'{o_.get("role", "").lower()} {o_.get("value")} ({(o_.get("period") or {}).get("start")} to {(o_.get("period") or {}).get("end")}, document {(o_.get("doc_sha256") or "")[:12]}, cell {(o_.get("locator") or {}).get("table")}/{(o_.get("locator") or {}).get("row")}/{(o_.get("locator") or {}).get("col")})' for o_ in dv.get("operands") or [])
                ops_fr = "; ".join(f'{"période longue" if o_.get("role") == "LONGER" else "période courte"} {o_.get("value")} ({(o_.get("period") or {}).get("start")} au {(o_.get("period") or {}).get("end")}, document {(o_.get("doc_sha256") or "")[:12]}, cellule {(o_.get("locator") or {}).get("table")}/{(o_.get("locator") or {}).get("row")}/{(o_.get("locator") or {}).get("col")})' for o_ in dv.get("operands") or [])
                add(claim(f"derived-input-{r_['id']}", "CALCULATION",
                          f"Derived amount {r_['id']} ({r_.get('ref')}): {dv.get('equation')}, a DERIVED flow for {rp.get('start')} to {rp.get('end')} computed from two located source cells [{ops_en}]; what the cells mean has not been reviewed. Using this past flow as a receipt on {dt_en} is an ASSUMPTION: {r_.get('note')}.",
                          f"Montant dérivé {r_['id']} ({r_.get('ref')}) : {dv.get('equation')}, un flux DÉRIVÉ du {rp.get('start')} au {rp.get('end')} calculé à partir de deux cellules sources localisées [{ops_fr}] ; le sens des cellules n'a pas été revu. Utiliser ce flux passé comme encaissement le {dt_fr} est une HYPOTHÈSE : {r_.get('note')}.",
                          {"kind": "derived_input", "semantics": dv.get("semantics"), "bridge": dv.get("bridge"), "equation": dv.get("equation"), "result_period": rp, "support": dv.get("support"),
                           "operands": [{k: o_.get(k) for k in ("role", "oid", "value", "doc_sha256", "locator", "period", "published_at")} for o_ in dv.get("operands") or []]}, (dv.get("result") or {}).get("value")))
    term = sm.get("terminal")
    if term:
        add(claim("terminal", "CALCULATION", f"End of horizon: margin {term.get('margin')} ({unit_en}).", f"Fin de l'horizon : marge {term.get('margin')} ({unit_fr}).", calc, {"margin": term.get("margin")}))
    for s_ in res.get("solve") or []:
        if s_.get("status") == "SOLVED_EXACT_AND_VERIFIED":
            add(claim(f"recovery-{s_['path']}", "CALCULATION", f"{_lab(s_.get('label')) or s_['path']}: {s_['required']}, verified by substitution.", f"{_lab(s_.get('label'), 'fr') or s_['path']} : {s_['required']}, vérifié par substitution.", dict(calc, kind="reverse_solve", path=s_["path"]), s_["required"]))
        elif s_.get("status") == "NOT_FEASIBLE_WITHIN_DOMAIN":
            add(claim(f"recovery-{s_['path']}", "CALCULATION", f"{_lab(s_.get('label')) or s_['path']}: not reachable within the permitted range (short by {s_['shortfall_at_upper_bound']} at the maximum).", f"{_lab(s_.get('label'), 'fr') or s_['path']} : hors d'atteinte dans la plage permise (manque {s_['shortfall_at_upper_bound']} au maximum).", dict(calc, kind="reverse_solve", path=s_["path"]), s_["shortfall_at_upper_bound"]))
    sr = res.get("search") or {}
    if (sr.get("witness") or {}).get("worst"):
        wi = sr["witness"]["worst"]; pt = ", ".join(f"{k}={v}" for k, v in wi["point"].items())
        add(claim("counterexample", "CALCULATION", f"Strongest displayed counterexample within the searched domain: {pt} → {wi['binding_period']}, margin {wi['binding_margin']} ({unit_en}). {sr['failing']} of {sr['tested']} tested combinations fail (a count, not a probability).", f"Contre-exemple le plus fort affiché dans le domaine testé : {pt} → {wi['binding_period']}, marge {wi['binding_margin']} ({unit_fr}). {sr['failing']} des {sr['tested']} combinaisons testées échouent (un décompte, pas une probabilité).", dict(calc, kind="search_witness"), {"point": wi["point"], "margin": wi["binding_margin"]}))
    elif sr.get("tested"):
        add(claim("counterexample", "CALCULATION", f"No counterexample within the searched domain ({sr['tested']} tested combinations).", f"Aucun contre-exemple dans le domaine testé ({sr['tested']} combinaisons testées).", dict(calc, kind="search_domain"), sr.get("tested")))
    # inputs that matter: only those a recorded question can change, or that bind the result
    ana = analysis or {}; matters = sorted({p_ for q in ana.get("questions", []) if q["category"] in ("CAN_CHANGE_RESULT", "MARGIN_ONLY", "STRUCTURAL_BLOCKER") for p_ in (q.get("dependency") or {}).get("engine_inputs", [])})
    used = []
    for p_ in matters:
        o = T._origin_for(spec, p_) or {}; raw = T._get(spec["base"], p_); qids = [q["id"] for q in ana.get("questions", []) if p_ in (q.get("dependency") or {}).get("engine_inputs", [])]
        if raw is None:                                          # the input exists only among recorded alternatives; no value is implied
            add(claim(f"input-{p_}", "INPUT", f"{p_}: no value in the current record; it appears only in the alternatives of {', '.join(qids)}.", f"{p_} : aucune valeur dans le dossier actuel ; il n'apparaît que dans les alternatives de {', '.join(qids)}.", {"appears_in_alternatives_of": qids}, None))
            used.append(p_); continue
        kind = "SOURCE" if o.get("origin") == "SOURCE" else "INPUT"; ref = {k: o.get(k) for k in ("origin", "ref", "as_of", "quote", "note") if o.get(k)} or {"origin_recorded": False, "questions": qids}
        en_ = f"{p_}: {raw} — " + (f"source, as of {o.get('as_of')}" if kind == "SOURCE" else f"{(o.get('origin') or 'assumption').lower()}: {_lab(o.get('note')) or 'stated input'}") + (" (original wording)" if o.get("quote") else "")
        fr_ = f"{p_} : {raw} — " + (f"source, au {o.get('as_of')}" if kind == "SOURCE" else f"{(o.get('origin') or 'hypothèse').lower()} : {_fr_note(o.get('note')) or 'donnée indiquée'}") + (" (texte original)" if o.get("quote") else "")
        add(claim(f"input-{p_}", kind, en_, fr_, ref, raw)); used.append(p_)
    # unknown prerequisites and open questions stay in the brief, in the record's own words
    for u in trace["unknown_prerequisites"]:
        add(claim(f"prereq-{u['condition']}-{u['prerequisite']}", "UNKNOWN", f"Release condition {u['condition']} on account {u['account']}: prerequisite {u['prerequisite']} is unknown. The answer does not assume it.", f"Condition de déblocage {u['condition']} sur le compte {u['account']} : la condition préalable {u['prerequisite']} est inconnue. La réponse ne la suppose pas.", {"case_digest": spec["case"]["digest"], "field": "release_conditions"}))
    next_sources = []
    for q in ana.get("questions", []):
        if q["category"] == "NOT_ANALYSED" or q.get("next_source"):
            n = q.get("next_source") or {}
            q_en, q_fr = _lab(q.get("text")) or q["id"], _lab(q.get("text"), "fr") or q["id"]
            add(claim(f"next-{q['id']}", "NEXT_SOURCE", f"Next question ({q['category']}): {q_en}. Would be answered by: {_lab(n.get('source_class')) or 'a primary document stating it'}.", f"Prochaine question ({q['category']}) : {q_fr}. Réponse attendue de : {_lab(n.get('source_class'), 'fr') or 'un document primaire qui l’indique'}.", {"question": q["id"], "category": q["category"], "witness": q.get("witness")}))
            next_sources.append(q["id"])
    # limits (the engine's own, plus this draft's)
    lims = [(l_, l_) for l_ in T.LIMITS]
    if spec.get("coverage_scope"):
        lims.append((_lab(spec["coverage_scope"]), _lab(spec["coverage_scope"], "fr")))
    au = spec.get("authoring") or {}
    if au.get("obligation") and not au.get("payment_date_supported"):
        lims.append((f"The payment date of {au['obligation']['key']} is not stated; it is tested at the period end only.", f"La date de paiement de {au['obligation']['key']} n'est pas indiquée ; elle n'est testée qu'en fin de période."))
    if any(r_.get("derived") for c_ in spec.get("checkpoints") or [] for r_ in c_.get("receipts") or []):     # R03-30: only drafts with a derived amount get this line
        lims.append(("A derived amount is exact arithmetic on two located source cells; it is not a reviewed fact, not observed cash and not a forecast. Its use as a future receipt is your assumption.",
                     "Un montant dérivé est une arithmétique exacte sur deux cellules sources localisées ; ce n'est ni un fait revu, ni une trésorerie observée, ni une prévision. Son usage comme encaissement futur est votre hypothèse."))
    if any("receipts" in c_ for c_ in spec.get("checkpoints") or []):
        lims.append(("Payment-date check with dated receipts: the same-day order is not stated (receipts-first and payments-first are both tested); the allocation of the period's other flows up to the payment date is an assumption; an unknown receipt date is never treated as on time.",
                     "Contrôle à la date de paiement avec encaissements datés : l'ordre du jour n'est pas indiqué (encaissements d'abord et paiements d'abord sont testés) ; la répartition des autres flux de la période jusqu'à la date de paiement est une hypothèse ; une date d'encaissement inconnue n'est jamais traitée comme ponctuelle."))
    for i, (en_, fr_) in enumerate(lims):
        add(claim(f"limit-{i}", "LIMIT", en_, _fr_limit(en_) if fr_ == en_ else fr_))
    sources = [{"title": s_.get("title"), "url": s_.get("url"), "available_at": s_.get("available_at"), "retrieved_at": s_.get("retrieved_at"), "content": "REFERENCE_ONLY"} for s_ in case.get("sources", [])]
    packet = owner_packet(spec, analysis or {}, thesis_id)
    brief = {"schema": SCHEMA, "thesis": {"id": thesis_id, "version": thesis_version, "spec_digest": spec["spec_digest"], "case_digest": spec["case"]["digest"], "entity": spec["entity"]}, "input_bundle": bundle, "cutoff": cut, "status": base["status"], "claims": claims, "owner_packet": packet, "sources": sources,
             "omissions": {"source_documents": "not included (reference only); short quotations travel inside the claims and the case", "analysis": ana.get("excluded_questions") or [], "live_authority": "NONE — no confirmation, token or approval"}, "review": "DRAFT — machine-assembled; not an owner review", "probability_claim": False}
    brief["brief_digest"] = w.digest({k: v for k, v in brief.items() if k not in ("brief_digest",)})
    return brief


def _fr_note(v):
    from v9.delta.i18n_fr import fr
    if isinstance(v, dict):
        return v.get("fr") or fr(v.get("en", ""))
    return fr(v) if isinstance(v, str) else v


def _fr_limit(en):
    from v9.delta.i18n_fr import fr
    return fr(en)


def owner_packet(spec, analysis, thesis_id) -> dict:
    """Pending owner decisions and source research, separated. Consequences are the recorded witness; nothing is preselected."""
    dec = []; res = []
    for q in analysis.get("questions", []):
        item = {"question_id": q["id"], "text": q.get("text"), "category": q["category"], "kind": q.get("kind"), "alternatives": [{"label": c.get("label")} for c in q.get("candidates", [])], "consequence_in_domain": q.get("reason"), "witness": q.get("witness"), "state": "PENDING",
                "review_link": {"path": "/review/workspace", "matter": f'M:{spec["entity"]}:{q["id"]}'}, "selected": None}
        (dec if q.get("kind") == "OWNER_POLICY_CHOICE" or q["category"] in ("CAN_CHANGE_RESULT", "MARGIN_ONLY", "NO_MODELED_EFFECT") and q.get("kind") == "AMBIGUOUS_INTERPRETATION" else res).append(item)
    return {"schema": PACKET_SCHEMA, "thesis_id": thesis_id, "spec_digest": spec["spec_digest"], "owner_decisions": dec, "source_research": res, "batch_accept": False, "no_default_selection": True, "authority": "NONE — this packet records and confirms nothing; decisions use the existing per-action preview and confirmation", "viewing_is_not_a_decision": True}


def replay(desk, blob) -> dict:
    t = blob["thesis"]; st = TV.store_for(desk); rec = st.get(t["id"], t["version"])
    if rec["spec"]["spec_digest"] != t["spec_digest"]:
        return {"status": "STALE", "reason": "this brief is pinned to another thesis version"}
    spec = rec["spec"]; case = st.case(spec["case"]["digest"]); b = compose(spec, case, thesis_id=t["id"], thesis_version=t["version"], analysis=_analysis(desk, t["id"], rec, spec, case, None))
    a_claims, b_claims = {c["id"]: c for c in blob["claims"]}, {c["id"]: c for c in b["claims"]}
    return {"status": "REPRODUCED" if a_claims == b_claims else "NOT_REPRODUCED", "claims_checked": len(a_claims)}


# ---------------------------------------------------------------- R03-11 reserve R3: compare two briefs claim by claim
CHANGE_KINDS = ("SOURCE", "ASSUMPTION", "DATE", "NUMERIC_RESULT", "WORDING", "ADDED", "REMOVED", "TRANSLATION_ONLY", "REFERENCE_DETAIL")
_NUM = __import__("re").compile(r"-?\d[\d,]*(?:\.\d+)?")


def compare_briefs(a: dict, b: dict) -> dict:
    """Claim-by-claim comparison by stable claim id. A changed source with an unchanged number stays visible; a French-only wording
    change is not a financial change. Reports categories, never a verdict."""
    ca, cb = {c["id"]: c for c in a["claims"]}, {c["id"]: c for c in b["claims"]}; rows = []
    for cid in sorted(set(ca) | set(cb)):
        x, y = ca.get(cid), cb.get(cid)
        if x is None:
            rows.append({"claim": cid, "kind": "ADDED", "new": y["en"]}); continue
        if y is None:
            rows.append({"claim": cid, "kind": "REMOVED", "old": x["en"]}); continue
        if x == y:
            continue
        kinds = []
        r_x, r_y = x.get("ref") or {}, y.get("ref") or {}
        if r_x.get("ref") != r_y.get("ref") or r_x.get("quote") != r_y.get("quote") or r_x.get("calculation") != r_y.get("calculation") or r_x.get("input_bundle") != r_y.get("input_bundle"):
            kinds.append("SOURCE")
        if r_x.get("origin") != r_y.get("origin") or r_x.get("note") != r_y.get("note"):
            kinds.append("ASSUMPTION")
        if r_x.get("as_of") != r_y.get("as_of") or (cid == "cutoff"):
            kinds.append("DATE")
        if x.get("value") != y.get("value") or _NUM.findall(x["en"]) != _NUM.findall(y["en"]):
            kinds.append("NUMERIC_RESULT")
        en_same, fr_same = x["en"] == y["en"], x["fr"] == y["fr"]
        kinds = kinds or (["TRANSLATION_ONLY"] if en_same and not fr_same else (["REFERENCE_DETAIL"] if en_same and fr_same else ["WORDING"]))
        rows.append({"claim": cid, "kinds": kinds, "old": x["en"], "new": y["en"], "old_ref": r_x, "new_ref": r_y})
    groups = {k: [r["claim"] for r in rows if k in r.get("kinds", [r.get("kind")])] for k in CHANGE_KINDS}
    return {"schema": "yuclaw.research-brief.diff/1", "a": a["thesis"], "b": b["thesis"], "changed": rows, "groups": groups, "financial_change": bool(groups["SOURCE"] or groups["ASSUMPTION"] or groups["NUMERIC_RESULT"] or groups["DATE"]) or bool(groups["ADDED"]) or bool(groups["REMOVED"]), "note": "categories over claim ids; no claim of importance or probability is made"}


# ---------------------------------------------------------------- R03-14 W8: the financing question, from the same claim machinery
FIN_SCHEMA = "yuclaw.research-brief.financing/1"
_ORIGIN_KIND = {"SOURCE": "SOURCE", "ASSUMPTION": "INPUT", "UNKNOWN": "UNKNOWN"}
_STATUS = {"HOLDS": ("every payment in the horizon is met", "chaque paiement de l'horizon est couvert"), "FAILS": ("a payment in the horizon is not met", "un paiement de l'horizon n'est pas couvert"),
           "CONDITIONAL": ("the outcome depends on an unknown prerequisite or date", "le résultat dépend d'une condition ou d'une date inconnue"), "DEPENDS_ON_SAME_DAY_ORDER": ("the outcome depends on the order of same-day payments", "le résultat dépend de l'ordre des paiements du même jour"),
           "INCOMPLETE": ("the tested branches are incomplete", "les branches testées sont incomplètes"), "UNSUPPORTED_FEATURE": ("a term uses a feature this workbench does not model", "une modalité utilise une caractéristique non modélisée")}


def _n(v, lang):
    """Display formatting only; the claim's `value` keeps the exact string."""
    if v is None:
        return "—"
    s_ = str(v); neg = s_.startswith("-"); s_ = s_.lstrip("-"); ip, _, fp = s_.partition(".")
    out = ""
    while len(ip) > 3:
        out = ((" " if lang == "fr" else ",") + ip[-3:]) + out; ip = ip[:-3]
    return ("−" if neg else "") + ip + out + ((("," if lang == "fr" else ".") + fp) if fp else "")


_ENUM = {"STATED_CASH_EVENTS": ("stated dated cash interest", "intérêts en espèces datés indiqués"), "FIXED_RATE": ("fixed rate", "taux fixe"), "FLOATING": ("floating rate", "taux variable"), "PRINCIPAL": ("at principal", "au principal"), "ACCRETED": ("accreted amount", "montant capitalisé"), "STATED_AMOUNT": ("a stated amount", "un montant indiqué"),
         "ROUND_DOWN_CASH_IN_LIEU": ("round down, cash in lieu", "arrondi inférieur, soulte en espèces"), "ROUND_DOWN_NO_CASH": ("round down, no cash", "arrondi inférieur, sans soulte")}


def _unit_fr(u):
    return str(u).replace(" per share", " par action").replace("millions of shares", "millions d'actions").replace("thousands of shares", "milliers d'actions").replace(" millions", " (millions)").replace(" thousands", " (milliers)").replace("percent per year", "pour cent par an")


def compose_financing(cmp: dict, *, project: str | None, comparison: dict, alternatives: list, calendar: dict) -> dict:
    """A brief of one saved financing comparison: question, dated funding condition, alternative terms (by origin), first failure or
    conditional coverage, later obligations, share consequences, the counterexample, the next source question and the unknowns.
    Every sentence is a claim with a reference to the comparison result or the term it states; nothing else is written."""
    claims = []; add = claims.append; b = cmp["basis"]; unit = b.get("unit"); rd = cmp["result_digest"]
    calc = lambda col, field: {"calculation": "financing.compare", "result_digest": rd, "comparison": comparison, "column": col, "field": field}
    add(claim("question", "QUESTION", cmp["question"], cmp["question"], {"comparison": comparison}, cmp["question"]))
    add(claim("basis", "INPUT", f"Basis: {b.get('currency')} ({unit}); entity {b.get('entity') or 'not stated'}; horizon to {b.get('horizon_end') or 'not stated'}; opening cash {_n(b.get('opening_cash'), 'en')}; existing shares {_n(b.get('opening_shares'), 'en')} (millions).",
              f"Base : {b.get('currency')} ({unit}) ; entité {b.get('entity') or 'non indiquée'} ; horizon jusqu'au {b.get('horizon_end') or 'non indiqué'} ; trésorerie d'ouverture {_n(b.get('opening_cash'), 'fr')} ; actions existantes {_n(b.get('opening_shares'), 'fr')} (millions).",
              {"calendar": calendar, "field": "basis"}, {k: b.get(k) for k in ("currency", "unit", "entity", "horizon_end", "opening_cash", "opening_shares")}))
    from v9.delta import financing as F
    for a in alternatives:
        pv = F.preview(a)
        for t in pv["terms"]:
            kind = _ORIGIN_KIND[t["origin"]]; tag_en = {"SOURCE": "source", "ASSUMPTION": "hypothetical", "UNKNOWN": "unknown"}[t["origin"]]; tag_fr = {"SOURCE": "source", "ASSUMPTION": "hypothétique", "UNKNOWN": "inconnu"}[t["origin"]]
            vv = t["value"] if not isinstance(t["value"], (list, dict)) else "; ".join(f'{z.get("date")} {z.get("amount")}' if isinstance(z, dict) else "-".join(map(str, z)) for z in t["value"]) if isinstance(t["value"], list) else json.dumps(t["value"], sort_keys=True)
            ve, vf = _ENUM.get(str(vv), (vv, vv))
            add(claim(f"term-{a['id']}-{t['field']}", kind, f"{a.get('label') or a['id']}: {t['field']} = {ve}{(' ' + t['unit']) if t['unit'] and t['unit'] != 'date' else ''} ({tag_en}).", f"{a.get('label') or a['id']} : {t['field']} = {vf}{(' ' + _unit_fr(t['unit'])) if t['unit'] and t['unit'] != 'date' else ''} ({tag_fr}).",
                      {"alternative": a["id"], "field": t["field"], "origin": t["origin"], "ref": t.get("ref")}, t["value"]))
        for m in pv["missing"]:
            add(claim(f"missing-{a['id']}-{m['field']}", "UNKNOWN", f"{a.get('label') or a['id']}: {m['field']} is not stated; it blocks {', '.join(m['blocks']) or 'no computed output'}.", f"{a.get('label') or a['id']} : {m['field']} n'est pas indiqué ; cela bloque {', '.join(m['blocks']) or 'aucun résultat calculé'}.", {"alternative": a["id"], "field": m["field"]}, None))
    failing = []
    for col in cmp["columns"]:
        cid = col["id"]
        if col.get("refused"):
            add(claim(f"result-{cid}", "CALCULATION", f"{col['label']}: not computed ({col['refused']['reason']}).", f"{col['label']} : non calculé ({col['refused']['reason']}).", calc(cid, "refused"), None)); continue
        st = _STATUS.get(col["status"], (col["status"], col["status"]))
        add(claim(f"result-{cid}", "CALCULATION", f"{col['label']}: under the stated terms {st[0]}.", f"{col['label']} : selon les modalités indiquées, {st[1]}.", calc(cid, "status"), col["status"]))
        fu = col.get("first_unmet_date")
        if fu:
            failing.append((cid, col, fu))
            add(claim(f"first-unmet-{cid}", "CALCULATION", f"{col['label']}: first unmet date {fu['date']}: {_n(fu['due'], 'en')} due, {_n(fu['shortfall'], 'en')} short ({unit}). This is an unmet payment under the stated inputs, not a funded negative balance.",
                      f"{col['label']} : première date non couverte le {fu['date']} : {_n(fu['due'], 'fr')} dus, manque {_n(fu['shortfall'], 'fr')} ({unit}). C'est un paiement non couvert selon les données indiquées, pas un solde négatif financé.", calc(cid, "first_unmet_date"), {"date": fu["date"], "due": fu["due"], "shortfall": fu["shortfall"]}))
        for pid_, v in sorted((col.get("cash_after_payments") or {}).items()):
            if v and v.get("eligible_cash_after") is not None:
                add(claim(f"after-{cid}-{pid_}", "CALCULATION", f"{col['label']}: eligible cash after payment {pid_} ({v['date']}): {_n(v['eligible_cash_after'], 'en')} ({unit}).", f"{col['label']} : trésorerie admissible après le paiement {pid_} ({v['date']}) : {_n(v['eligible_cash_after'], 'fr')} ({unit}).", calc(cid, f"cash_after_payments.{pid_}"), v["eligible_cash_after"]))
        later = [o for o in (col.get("future_obligations") or [])]
        if later:
            tot = sum((__import__("decimal").Decimal(o["amount"]) for o in later), __import__("decimal").Decimal(0))
            add(claim(f"obligations-{cid}", "CALCULATION", f"{col['label']}: contractual cash obligations it adds: " + "; ".join(f"{o['date']} {_n(o['amount'], 'en')}" for o in later) + f" (total {_n(format(tot, 'f'), 'en')}).",
                      f"{col['label']} : obligations contractuelles de trésorerie ajoutées : " + "; ".join(f"{o['date']} {_n(o['amount'], 'fr')}" for o in later) + f" (total {_n(format(tot, 'f'), 'fr')}).", calc(cid, "future_obligations"), [{"date": o["date"], "amount": o["amount"]} for o in later]))
        if col.get("new_shares") is not None and cid != "BASELINE":
            ow = col.get("ownership") or {}
            add(claim(f"shares-{cid}", "CALCULATION", f"{col['label']}: new shares {_n(col['new_shares'], 'en')} million; after the transaction {_n(col.get('post_shares'), 'en')} million" + (f"; existing holders keep {ow['retained_exact']} of the modeled share count ({_n(ow['retained_percent_display'], 'en')} %)" if ow.get("retained_exact") else "") + ". Not a forecast of value or return.",
                      f"{col['label']} : actions nouvelles {_n(col['new_shares'], 'fr')} millions ; après l'opération {_n(col.get('post_shares'), 'fr')} millions" + (f" ; les porteurs existants conservent {ow['retained_exact']} du nombre d'actions modélisé ({_n(ow['retained_percent_display'], 'fr')} %)" if ow.get("retained_exact") else "") + ". Ce n'est pas une prévision de valeur ou de rendement.",
                      calc(cid, "ownership"), {"new_shares": col["new_shares"], "post_shares": col.get("post_shares"), "retained_exact": ow.get("retained_exact"), "retained_percent_display": ow.get("retained_percent_display")}))
        for me in col.get("missing_evidence") or []:
            add(claim(f"unknown-{cid}-{me}", "UNKNOWN", f"{col['label']}: {me} is not known; the answer does not assume it and gives no probability.", f"{col['label']} : {me} est inconnu ; la réponse ne le suppose pas et ne donne aucune probabilité.", calc(cid, "missing_evidence"), me))
    holds = [c for c in cmp["columns"] if c.get("status") == "HOLDS" and c["id"] != "BASELINE"]
    if failing:
        cid, col, fu = next(((c, x, f) for c, x, f in failing if c != "BASELINE"), failing[0])
        add(claim("counterexample", "CALCULATION", f"Counterexample to 'every alternative covers the horizon': {col['label']} leaves {fu['date']} short by {_n(fu['shortfall'], 'en')} ({unit})" + (f", while {holds[0]['label']} meets it on these inputs" if holds else "") + ". A comparison of stated cases, not a recommendation.",
                  f"Contre-exemple à « chaque option couvre l'horizon » : {col['label']} laisse le {fu['date']} un manque de {_n(fu['shortfall'], 'fr')} ({unit})" + (f", alors que {holds[0]['label']} le couvre avec ces données" if holds else "") + ". Une comparaison de cas indiqués, pas une recommandation.", calc(cid, "first_unmet_date"), {"column": cid, "date": fu["date"], "shortfall": fu["shortfall"]}))
        dec = next((a for a in alternatives if a["id"] == cid), None)
        if dec is not None:
            hyp = [t for t in F.preview(dec)["terms"] if t["origin"] != "SOURCE" and t["field"] in ("amount", "maturity", "cash_interest_events", "repayments", "rate_percent", "original_principal", "redemption_basis", "cash_interest_due", "date", "gross_proceeds", "issue_price")]
            if hyp:
                fs = ", ".join(t["field"] for t in hyp)
                add(claim("next-source", "NEXT_SOURCE", f"Next source question: which document states {fs} for {dec.get('label') or dec['id']}? These terms are hypothetical here and decide the {fu['date']} result ({_n(fu['due'], 'en')} due, {_n(fu['shortfall'], 'en')} short).",
                          f"Prochaine question documentaire : quel document indique {fs} pour {dec.get('label') or dec['id']} ? Ces modalités sont hypothétiques ici et décident du résultat du {fu['date']} ({_n(fu['due'], 'fr')} dus, manque {_n(fu['shortfall'], 'fr')}).", {"alternative": dec["id"], "fields": [t["field"] for t in hyp], "payment_date": fu["date"]}, [t["field"] for t in hyp]))
    for i, (en_, fr_) in enumerate((("No best option, discount rate, probability, share-price forecast or fairness assessment is given.", "Aucune meilleure option, aucun taux d'actualisation, aucune probabilité, aucune prévision de cours ni évaluation d'équité n'est donnée."),
                                    ("Ownership ratios are shares of the modeled share count, not investment returns.", "Les ratios de détention sont des parts du nombre d'actions modélisé, pas des rendements."),
                                    ("All terms marked hypothetical are scenario inputs, not source facts; no term is approved.", "Toutes les modalités marquées hypothétiques sont des hypothèses de scénario, pas des faits sourcés ; aucune n'est approuvée."))):
        add(claim(f"limit-fin-{i}", "LIMIT", en_, fr_))
    brief = {"schema": FIN_SCHEMA, "project": project, "comparison": comparison, "calendar": calendar, "result_digest": rd, "claims": claims, "review": "DRAFT — machine-assembled; not an owner review", "owner_acceptance": "NOT_GRANTED", "probability_claim": False,
             "thesis": {"id": comparison.get("id"), "version": comparison.get("rev")}}
    brief["brief_digest"] = w.digest({k: v for k, v in brief.items() if k != "brief_digest"})
    return brief


def parity(brief: dict) -> dict:
    """EN/FR agreement: the same claim ids, the same stored values, and the same numbers once French formatting is normalized. Quotations keep their own language."""
    import re as _re
    bad = []
    for c in brief["claims"]:
        norm = lambda t, fr: sorted((x.replace("\u202f", "").replace("\u00a0", "").replace(" ", "").replace(",", ".") if fr else x.replace(",", "").replace(" ", "")) for x in _re.findall(r"−?\d(?:[\d,\u00a0\u202f ]*\d)?(?:[.,]\d+)?", t))
        ne, nf = norm(c["en"], False), norm(c["fr"], True)
        if [x.replace("−", "-") for x in ne] != [x.replace("−", "-") for x in nf]:
            bad.append({"claim": c["id"], "en_numbers": ne, "fr_numbers": nf})
    return {"claims": len(brief["claims"]), "mismatches": bad, "state": "PARITY" if not bad else "MISMATCH"}


def classify_diff(diff: dict) -> dict:
    """Financial, source-only and language-only changes kept apart (compare_briefs groups, unchanged)."""
    g = diff["groups"]; fin = bool(g["NUMERIC_RESULT"] or g["DATE"] or g["ASSUMPTION"] or g["ADDED"] or g["REMOVED"])
    src = bool(g["SOURCE"]) and not fin; lang = bool(g["TRANSLATION_ONLY"]) and not fin and not g["SOURCE"] and not g["WORDING"]
    return {"financial_change": fin, "source_only_change": src, "language_only_change": lang, "groups": {k: v for k, v in g.items() if v}}


def export_financing(brief: dict) -> bytes:
    """Private export: draft and acceptance statuses kept; refuses local absolute paths and authority-bearing fields."""
    from v9.delta import ppackage as PP, research as R
    bad = R.authority_fields(brief); paths = PP._sanitize_paths(brief)
    if bad or paths:
        raise DeltaRefusal("BRIEF_EXPORT", f"refused: authority fields {bad[:3]} / local paths {paths[:3]}")
    return (json.dumps(brief, indent=1, ensure_ascii=False, sort_keys=True, default=str) + "\n").encode("utf-8")
