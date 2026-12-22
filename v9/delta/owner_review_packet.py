"""R03-8 B3 — compact EN/FR owner review packet built from the CURRENT desk records (review workspace items, thesis spec
origins, the change replay, ledger reviews). It names each precise judgment, keeps source research and discretionary
model-policy choices separate, links every item to the existing record in both languages, and records NO decision:
every judgment is PENDING with a blank decision. Exported copies are informational history, never reusable authority
(a package refuses to install owner decisions; the owner decides only through the local signed-in confirm step)."""
from __future__ import annotations

import json

from v9.delta import desk as K, owner_auth as OA, review_view as RVV, thesis as T, thesis_view as TV
from v9.delta.contracts import DeltaRefusal
from v9.delta.store import now_ts

SCHEMA = "yuclaw.owner-review-packet/1"
AUTHORITY = {"en": "NONE — informational review material. It records no decision and cannot authorize one, here or in another workspace.",
             "fr": "AUCUNE — matériel d'examen informatif. Il n'enregistre aucune décision et ne peut en autoriser aucune, ici ou dans un autre espace."}


def _digest(x) -> str:
    import hashlib
    return hashlib.sha256(json.dumps(x, sort_keys=True, ensure_ascii=False, separators=(",", ":"), default=str).encode("utf-8")).hexdigest()


def _record_links(mid):
    return {"en": K.href("/review/workspace", "en", {"matter": mid}), "fr": K.href("/review/workspace", "fr", {"matter": mid})}


def _consequences(it):
    return [{"reading": r["label"], "condition": r["status"], "min_margin": r.get("min_margin"), "terminal": r.get("terminal"), "first_gap": r.get("first_gap"),
             "would_set": [w_ for w_ in r.get("would_set") or [] if str(w_["from"]) != str(w_["to"])]} for r in it.get("readings", [])]


def _context_facts(it):
    return [{k: l.get(k) for k in ("fact_id", "record_id", "value", "unit", "period", "source_id", "effective_status")} for l in it.get("ledger") or [] if l.get("record_id")]


def build(desk, entity: str = "CNQ", thesis_id: str = "CNQ-T2", store=None) -> dict:
    ws = RVV.build(desk, store); its = {i["matter_id"]: i for i in ws["items"] if i.get("entity") == entity and i.get("thesis_id") == thesis_id}
    if not its:
        raise DeltaRefusal("OWNER_PACKET", f"no review records for {entity} {thesis_id}")
    st = TV.store_for(desk); rec = st.get(thesis_id); spec = rec["spec"]; org = {o["path"]: o for o in spec.get("origins", [])}
    judg = []
    if "M:CNQ:U-capex" in its:
        it = its["M:CNQ:U-capex"]
        judg.append({"id": "J1", "kind": "INTERPRETATION", "matter_id": it["matter_id"], "record": _record_links(it["matter_id"]),
                     "judgment": {"en": "Capex definition: which capital measure stands for Y1–Y2 capital spending in the cash condition — operating capital only, operating + net acquisition capital, or 9M 2026 gross spending annualized.",
                                  "fr": "Définition des investissements : quelle mesure représente les investissements A1–A2 dans la condition — capital d'exploitation seul, exploitation + acquisitions nettes, ou dépenses brutes des 9 mois 2026 annualisées."},
                     "question": it["question"], "scope": it.get("scope"), "passages": it.get("passages", []), "consequences": _consequences(it), "flips_condition": it.get("flips_condition"),
                     "affects": it.get("affected"), "context_facts": _context_facts(it), "decision": None, "status": "PENDING"})
        judg.append({"id": "J2", "kind": "INTERPRETATION", "matter_id": it["matter_id"], "record": _record_links(it["matter_id"]),
                     "judgment": {"en": "Carry-forward: may the FY2026 forecasts stated 6 Aug 2026 (Q2 MD&A), not restated in the Q3 documents, stand as the Y1–Y2 assumption until 2027 guidance is published?",
                                  "fr": "Report : les prévisions 2026 publiées le 6 août 2026 (rapport de gestion T2), non reprises au T3, peuvent-elles servir d'hypothèse A1–A2 jusqu'à l'orientation 2027 ?"},
                     "current_assumption": {"path": "capex", "origin": (org.get("capex") or {}).get("origin"), "note": (org.get("capex") or {}).get("note")},
                     "next_source": it.get("next_source"), "affects": it.get("affected"), "decision": None, "status": "PENDING"})
    if "M:CNQ:U-ocbase" in its:
        it = its["M:CNQ:U-ocbase"]
        judg.append({"id": "J3", "kind": "INTERPRETATION", "matter_id": it["matter_id"], "record": _record_links(it["matter_id"]),
                     "judgment": {"en": "Operating-cash base: is FY2025 reported operating cash before interest (held flat) representative for Y1–Y2, or another base?",
                                  "fr": "Base de trésorerie d'exploitation : l'exercice 2025 publié (maintenu constant) est-il représentatif pour A1–A2, ou une autre base ?"},
                     "question": it["question"], "scope": it.get("scope"), "current_assumption": {"path": "operating_cash", "note": (org.get("operating_cash") or {}).get("note")},
                     "passages": it.get("passages", []), "consequences": _consequences(it), "flips_condition": it.get("flips_condition"), "affects": it.get("affected"),
                     "context_facts": _context_facts(it), "decision": None, "status": "PENDING"})
    policy = []
    rp = desk.root / "theses" / "replays" / f"{thesis_id}.json"
    if rp.exists():
        r = json.loads(rp.read_text()); v = r["values"]
        policy.append({"id": "M1", "kind": "MODEL_POLICY", "record": {"en": K.href("/thesis", "en", {"company": entity, "tid": thesis_id}), "fr": K.href("/thesis", "fr", {"company": entity, "tid": thesis_id})},
                       "judgment": {"en": "Comparison shown as 'what changed' between v2 (Q2, Jul–Jun periods) and v4 (Q3, Oct–Sep periods): the changed-horizon comparison, or the like-for-like one that separates new information from period re-basing.",
                                    "fr": "Comparaison présentée comme « ce qui a changé » entre v2 (T2, périodes juil.–juin) et v4 (T3, périodes oct.–sept.) : à horizon modifié, ou à base comparable séparant l'information nouvelle du changement de base."},
                       "changed_horizon": {"old": v["old_margin_v2"], "new": v["new_margin_v4"], "like_for_like": False, "why_not": r["comparison"]["why_not"]},
                       "like_for_like": {"v2_information_on_v4_basis": v["v2_information_on_v4_basis"], "new_information": v["new_information_total"], "rebasing": v["rebasing_total"],
                                         "steps": r["attribution"]["steps"], "order": r["attribution"]["order"]},
                       "decomposition_status": {"en": "DRAFT — the displayed −823 −656 +2,514 = +1,035 (2,514 = 1,898 + 538 + 29 + 49) reconciles arithmetically at full precision; it is a sequential substitution, not independently verified financial attribution.",
                                                "fr": "BROUILLON — l'affichage −823 −656 +2 514 = +1 035 (2 514 = 1 898 + 538 + 29 + 49) se rapproche arithmétiquement en pleine précision ; c'est une substitution séquentielle, pas une attribution financière vérifiée indépendamment."},
                       "limits": r["limits"], "unchanged_assumptions": r["unchanged_assumptions"], "decision": None, "status": "PENDING"})
    research = [{"id": f"R{n}", "kind": "SOURCE_RESEARCH", "matter_id": it["matter_id"], "record": _record_links(it["matter_id"]), "question": it["question"], "next_source": it.get("next_source"),
                 "resolves_when": it.get("resolves_when"), "research_note": it.get("research_note"), "status": "AWAITING_SOURCE — not an owner judgment"}
                for n, it in enumerate([i for i in its.values() if i["group"] == "SOURCE_RESEARCH"], start=1)]
    history = [{"fact_id": l["fact_id"], "record_id": l.get("record_id"), "reviews": l.get("reviews", [])} for i in its.values() for l in i.get("ledger") or [] if l.get("reviews")]
    drafts = [{"item_id": i["item_id"], **{k: d.get(k) for k in ("action", "reading", "state", "actor_label", "saved_at")}} for i in its.values() for d in i.get("drafts", [])]
    mode = OA.status(store.root if store is not None else desk.root.parent / "research" / "ledger")   # the workspace whose decisions the web server guards
    core = {"schema": SCHEMA, "entity": entity, "thesis_id": thesis_id, "thesis_version": rec["version"], "spec_digest": spec["spec_digest"], "case_digest": spec["case"]["digest"],
            "judgments": judg, "model_policy": policy, "source_research": research,
            "facts_note": {"en": "Extracted figures are listed as context for the judgment that uses them. The owner is not asked to declare each extracted number true; a fact decision is a separate, optional operation.",
                           "fr": "Les chiffres extraits sont donnés comme contexte du jugement qui les utilise. Il n'est pas demandé au propriétaire de déclarer chaque chiffre exact ; une décision sur un fait est une opération distincte et facultative."},
            "review_history": {"ledger_reviews": history, "drafts": drafts, "status": "INFORMATIONAL — history as recorded; not reusable authority"},
            "owner_decision_mode": mode["state"],
            "draft_comparison": {"en": K.href("/review/compare", "en", {"tid": thesis_id}), "fr": K.href("/review/compare", "fr", {"tid": thesis_id}),
                                 "status": "DRAFT — compares the recorded readings side by side; decides nothing"}, "decisions": [], "authority": AUTHORITY,
            "how_to_decide": {"en": "The owner opens the linked record on the local desk (no password); each decision is previewed with its exact payload and written only by a separate confirmation. Choosing a reading creates a new thesis draft; nothing here is applied.",
                              "fr": "Le propriétaire ouvre l'enregistrement lié sur le bureau local (sans mot de passe) ; chaque décision est prévisualisée avec sa charge exacte et n'est enregistrée que par une confirmation distincte. Choisir une lecture crée une nouvelle ébauche ; rien ici n'est appliqué."}}
    return core | {"packet_digest": _digest(core), "generated_at": now_ts()}


def _t(v, lang):
    return TV.tr(v, lang) if isinstance(v, dict) else ("" if v is None else str(v))


L = {"en": {"title": "Owner review packet", "pending": "PENDING — decision blank", "judg": "Judgments for the owner", "policy": "Model-policy choice (discretionary)", "research": "Source research (not an owner judgment)",
            "open": "Open the existing record", "reading": "Reading", "cond": "Condition", "minm": "Minimum margin", "would": "Would set", "passage": "Original passage", "affects": "Would affect",
            "facts": "Context figures (as extracted)", "history": "Review history (informational)", "none": "none", "auth": "Owner decisions on this desk", "authority": "Authority",
            "current": "Current assumption", "next": "Next source", "ch": "Changed horizon", "lfl": "Like-for-like", "status": "Status", "decision": "Decision", "cmp": "Compare the readings side by side before deciding (draft; decides nothing)"},
     "fr": {"title": "Dossier d'examen du propriétaire", "pending": "EN ATTENTE — décision vide", "judg": "Jugements du propriétaire", "policy": "Choix de méthode (discrétionnaire)", "research": "Recherche de source (pas un jugement du propriétaire)",
            "open": "Ouvrir l'enregistrement existant", "reading": "Lecture", "cond": "Condition", "minm": "Marge minimale", "would": "Modifierait", "passage": "Passage original", "affects": "Toucherait",
            "facts": "Chiffres de contexte (tels qu'extraits)", "history": "Historique d'examen (informatif)", "none": "aucun", "auth": "Décisions du propriétaire sur ce bureau", "authority": "Autorité",
            "current": "Hypothèse actuelle", "next": "Source suivante", "ch": "Horizon modifié", "lfl": "Base comparable", "status": "Statut", "decision": "Décision", "cmp": "Comparer les lectures côte à côte avant de décider (brouillon ; ne décide rien)"}}


MODE_TEXT = {"en": {OA.MODE: "single-user, no password — explicit confirmation of each decision (not authentication)"},
             "fr": {OA.MODE: "utilisateur unique, sans mot de passe — confirmation explicite de chaque décision (pas une authentification)"}}


def v_packet(desk, lang, q=None, store=None) -> bytes:
    lang = "fr" if lang == "fr" else "en"; e = K.esc; l = L[lang]; pk = build(desk, store=store)
    o = [f'<p class="banner">{e(_t(pk["authority"], lang))}</p>',
         f'<p>{e(l["auth"])}: <strong>{e(MODE_TEXT[lang].get(pk["owner_decision_mode"], pk["owner_decision_mode"]))}</strong> · {e(pk["thesis_id"])} v{e(pk["thesis_version"])} · {e(pk["packet_digest"][:16])}</p>',
         f'<p class="mut">{e(_t(pk["how_to_decide"], lang))}</p>',
         f'<p><a href="{e(pk["draft_comparison"][lang])}">{e(l["cmp"])}</a></p>', f'<h2>{e(l["judg"])}</h2>']
    for j in pk["judgments"]:
        o.append(f'<article id="{e(j["id"])}" style="border-top:1px solid var(--line);padding-top:8px"><h3>{e(j["id"])} — {e(_t(j["judgment"], lang))}</h3>'
                 f'<p><span class="tag">{e(l["pending"])}</span> · {e(l["decision"])}: <strong>—</strong> · <a href="{e(j["record"][lang])}">{e(l["open"])} ({e(j["matter_id"])})</a> · <a href="{e(j["record"]["fr" if lang == "en" else "en"])}" lang="{"fr" if lang == "en" else "en"}">{"FR" if lang == "en" else "EN"}</a></p>')
        if j.get("current_assumption"):
            o.append(f'<p>{e(l["current"])}: <span lang="en">{e(j["current_assumption"].get("note"))}</span></p>')
        if j.get("consequences"):
            rows = [[e(_t(c["reading"], lang)), e(c["condition"]), e(c["min_margin"]), e("; ".join(f'{w_["path"]} {w_["from"]} → {w_["to"]}' for w_ in c["would_set"]) or "—")] for c in j["consequences"]]
            o.append(K.table(f'{j["id"]} (CAD millions)', [l["reading"], l["cond"], l["minm"], l["would"]], rows, numeric_from=2))
        af = j.get("affects") or {}
        if af:
            o.append(f'<p class="mut">{e(l["affects"])}: {e(", ".join(af.get("template_cells") or []) or "—")} · {e(", ".join(af.get("notebooks") or []) or "—")} · {e(", ".join(af.get("paths") or []) or "—")}</p>')
        for p in (j.get("passages") or [])[:4]:
            o.append(f'<p class="mut">{e(l["passage"])}: <span lang="en">“{e(p["quote"])}”</span> — <span style="overflow-wrap:anywhere">{e(p.get("url") or "(no URL recorded)")}</span> {e(str(p.get("available_at") or "")[:10])}</p>')
        if j.get("next_source"):
            o.append(f'<p class="mut">{e(l["next"])}: {e(_t(j["next_source"], lang))}</p>')
        if j.get("context_facts"):
            o.append(f'<details><summary>{e(l["facts"])} ({len(j["context_facts"])})</summary><ul style="overflow-wrap:anywhere">' + "".join(f'<li>{e(f["fact_id"])}: {e(f["value"])} {e(f["unit"])} · {e(f["period"])} · {e(f["effective_status"])}</li>' for f in j["context_facts"]) + "</ul></details>")
        o.append("</article>")
    o.append(f'<h2>{e(l["policy"])}</h2>')
    for m in pk["model_policy"]:
        o.append(f'<article id="{e(m["id"])}"><h3>{e(m["id"])} — {e(_t(m["judgment"], lang))}</h3><p><span class="tag">{e(l["pending"])}</span> · <a href="{e(m["record"][lang])}">{e(l["open"])}</a></p>'
                 f'<p>{e(l["ch"])}: {e(m["changed_horizon"]["old"])} → {e(m["changed_horizon"]["new"])} — <span lang="en">{e(m["changed_horizon"]["why_not"])}</span></p>'
                 f'<p>{e(l["lfl"])}: {e(m["like_for_like"]["v2_information_on_v4_basis"])} → {e(m["changed_horizon"]["new"])}; +{e(m["like_for_like"]["new_information"])} / {e(m["like_for_like"]["rebasing"])}</p>'
                 f'<p class="mut">{e(_t(m["decomposition_status"], lang))}</p><ul>' + "".join(f'<li lang="en">{e(s_["step"])}: {e(", ".join(f"{k} {v}" for k, v in s_["contribution"].items()))}</li>' for s_ in m["like_for_like"]["steps"]) +
                 "</ul><p class=\"mut\" lang=\"en\">" + e("; ".join(m["limits"])) + "</p></article>")
    o.append(f'<h2>{e(l["research"])}</h2><ul>' + "".join(f'<li>{e(r["id"])} — {e(_t(r["question"], lang))} · {e(l["next"])}: {e(_t(r["next_source"], lang))} · <a href="{e(r["record"][lang])}">{e(l["open"])}</a></li>' for r in pk["source_research"]) + "</ul>")
    o.append(f'<p class="mut">{e(_t(pk["facts_note"], lang))}</p><h2>{e(l["history"])}</h2><p>{e(l["history"])}: {len(pk["review_history"]["ledger_reviews"])} · drafts {len(pk["review_history"]["drafts"])} — {e(pk["review_history"]["status"])}</p>'
             f'<p><a href="{e(K.href("/review/owner-packet.json", lang, {}))}">JSON</a></p>')
    return K.shell(lang, l["title"], "desk", "".join(o), q or {}, None)


def export_json(desk, store=None) -> bytes:
    return json.dumps(build(desk, store=store), indent=1, ensure_ascii=False, default=str).encode("utf-8")
