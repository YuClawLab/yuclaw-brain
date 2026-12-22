"""Research brief page (R03-11 W7): the question, cutoff, result, counterexample, limits and next questions, each line a claim
with its source or calculation. EN/FR, no script. The review packet below it records nothing and preselects nothing."""
from __future__ import annotations

import json

from v9.delta import brief as _B, desk as K, research_brief as RB, thesis_view as TV
from v9.delta.contracts import DeltaRefusal

X = {"en": {"title": "Research brief", "banner": "A record of what the model shows under the stated inputs. Every line below is tied to a source or a calculation. Not a recommendation and not an owner review.", "q": "Question", "res": "Result", "cx": "Counterexample and recovery", "inputs": "Inputs that matter", "limits": "Limits", "next": "Next source questions", "cid": "Claim", "kind": "Kind", "ref": "Tied to", "open": "open source", "map": "Claim map", "packet": "Owner review packet (records nothing; nothing preselected)", "dec": "Pending owner decisions", "research": "Source research tasks", "pending": "pending", "alts": "Alternatives", "conseq": "Consequence in this domain", "go": "open the review page for this decision", "sources": "Documents referenced (not included in exports)", "dl": "Download (JSON)", "print": "Printable version", "unres": "Result is unresolved: see the listed missing inputs and next questions.", "none": "none recorded", "disc": "Reference only.", "review": "Draft, machine-assembled; not an owner review.", "q_all": "Unknown or ambiguous items keep their wording.", "fict": "FICTIONAL fixture"},
     "fr": {"title": "Note de recherche", "banner": "Un relevé de ce que montre le modèle selon les données indiquées. Chaque ligne ci-dessous est liée à une source ou un calcul. Ni une recommandation ni une revue du propriétaire.", "q": "Question", "res": "Résultat", "cx": "Contre-exemple et rétablissement", "inputs": "Données déterminantes", "limits": "Limites", "next": "Prochaines questions de source", "cid": "Assertion", "kind": "Nature", "ref": "Lié à", "open": "ouvrir la source", "map": "Carte des assertions", "packet": "Dossier de revue du propriétaire (n'enregistre rien ; rien de présélectionné)", "dec": "Décisions du propriétaire en attente", "research": "Tâches de recherche de source", "pending": "en attente", "alts": "Alternatives", "conseq": "Conséquence dans ce domaine", "go": "ouvrir la page de revue de cette décision", "sources": "Documents cités (non inclus dans les exports)", "dl": "Télécharger (JSON)", "print": "Version imprimable", "unres": "Résultat non résolu : voir les données manquantes et les questions suivantes.", "none": "aucune", "disc": "Référence seulement.", "review": "Brouillon assemblé par la machine ; pas une revue du propriétaire.", "q_all": "Les éléments inconnus ou ambigus gardent leur formulation.", "fict": "Jeu d'essai FICTIF"}}


def x(k, lang):
    return X["fr" if lang == "fr" else "en"][k]


def _load(desk, q, tkr):
    tid = q.get("tid", [""])[0]
    st = TV.store_for(desk); ids = TV.theses_for(desk, tkr)
    if not tid or tid not in ids:
        raise DeltaRefusal("DESK", "no such thesis for this company")
    v = q.get("v", [""])[0]
    return RB.build(desk, tid, int(v) if v.isdecimal() else None, priority_id=(q.get("ep", [""])[0] or None))


def _contexts(desk, tid, v):
    """R03-15: draft citation-context results for this question (isolated workspaces only), from evidence.completeness."""
    from v9.delta import research as R
    if not R.is_isolated(desk.root):
        return None
    from v9.delta import evidence as E
    c = E.completeness(desk, tid, v)
    return c if any(d.get("context_check") for r_ in c["inputs"] for d in r_["citations"]) else None


def export(desk, q, tkr) -> bytes:
    b = _load(desk, q, tkr)
    c = _contexts(desk, b["thesis"]["id"], b["thesis"]["version"])
    if c is not None:
        b = dict(b, source_contexts_draft=[{"fact_id": d["citation"].get("fact_id"), "results": d["context_check"]} for r_ in c["inputs"] for d in r_["citations"] if d.get("context_check")])
    return (json.dumps(b, indent=1, ensure_ascii=False, sort_keys=True, default=str) + "\n").encode("utf-8")


def _stored_values(desk, b) -> tuple:
    """R03-44 yj: the stored strings a composed brief may embed (the thesis record, its case, the claims' references and values, the packet
    and the sources): fr_generated leaves them byte for byte; only the brief's own template words are typeset on the page."""
    try:
        st = TV.store_for(desk); rec = st.get(b["thesis"]["id"], b["thesis"]["version"]); case = st.case(rec["spec"]["case"]["digest"])
    except (DeltaRefusal, KeyError, OSError, ValueError):
        rec, case = {}, {}
    return _frtypo.stored_strings(rec, case, [c.get("ref") for c in b["claims"]], [c.get("value") for c in b["claims"]], b.get("owner_packet"), b.get("sources"))


def _claim_li_(c, lang, keep=()):
    e = K.esc; txt = _frtypo.fr_generated(c["fr"], c["en"], keep) if lang == "fr" else c["en"]; r = c.get("ref") or {}     # R03-44 yj: page typography only (brief.json keeps its bytes)
    return f'<li id="{e(c["id"])}" data-claim="{e(c["id"])}">{e(txt)}</li>'          # R03-49 lead (R0349-LEAD-VISIBLE-KEYS-02): claim id kept in attributes, not shown


def _ref_txt(c, lang):
    r = c.get("ref") or {}
    if r.get("ref"):
        return f'{r.get("ref")} · {r.get("as_of") or ""}' + (f' · "{r.get("quote")}"' if r.get("quote") else "")
    if r.get("calculation"):
        return f'{r["calculation"]} · {str(r.get("input_bundle"))[:16]}'
    return ", ".join(f"{k}={TV.tr(v, lang) if k == 'note' else v}" for k, v in r.items() if k not in ("witness",)) or "—"


def v_brief(desk, lang, tkr, q) -> bytes:
    e = K.esc
    try:
        b = _load(desk, q, tkr)
    except DeltaRefusal as exc:
        return K.refused(K.shell(lang, x("title", lang), "thesis", f'{K.refusal_html(exc, lang)}', {}, tkr), exc)
    by = {}
    for c in b["claims"]:
        by.setdefault(c["kind"], []).append(c)
    _keep = _stored_values(desk, b) if lang == "fr" else ()
    _claim_li = lambda c, lang: _claim_li_(c, lang, _keep)                    # noqa: E731 -- R03-44 yj: the record values the claims embed keep their bytes
    ids = {"question", "cutoff", "policy", "result", "first_unmet", "payment_date", "same_day_order", "terminal"}
    head = [c for c in b["claims"] if c["id"] in ids]
    o = [f'<p class="banner">{e(x("banner", lang))}</p>']
    if b["status"] == "UNRESOLVED":
        o.append(f'<p class="flash" role="status"><strong>{e(x("unres", lang))}</strong></p>')
    o.append(f'<h2>{e(x("res", lang))}</h2><ul class="c">' + "".join(_claim_li(c, lang) for c in head) + "</ul>")
    ex = [c for c in b["claims"] if c["id"] == "counterexample" or c["id"].startswith("recovery-")]
    if ex:
        o.append(f'<h2>{e(x("cx", lang))}</h2><ul class="c">' + "".join(_claim_li(c, lang) for c in ex) + "</ul>")
    inp = by.get("SOURCE", []) + by.get("INPUT", [])
    inp = [c for c in inp if c["id"].startswith("input-")] + [c for c in b["claims"] if c["id"].startswith("derived-input-")]     # R03-30: a derived amount's computation and assumption
    if inp:
        o.append(f'<h2>{e(x("inputs", lang))}</h2><ul class="c">' + "".join(_claim_li(c, lang) for c in inp) + "</ul>")
    unk = [c for c in b["claims"] if c["kind"] == "UNKNOWN"]
    if unk:
        o.append("<h2>" + e("Conditions encore inconnues" if lang == "fr" else "Prerequisites still unknown") + '</h2><ul class="c">' + "".join(_claim_li(c, lang) for c in unk) + "</ul>")
    nx = [c for c in b["claims"] if c["kind"] == "NEXT_SOURCE"]
    if nx:
        o.append(f'<h2>{e(x("next", lang))}</h2><ul class="c">' + "".join(_claim_li(c, lang) for c in nx) + "</ul>")
    o.append(f'<h2>{e(x("limits", lang))}</h2><ul class="c">' + "".join(_claim_li(c, lang) for c in by.get("LIMIT", [])) + "</ul>")
    p = b["owner_packet"]
    o.append(f'<h2>{e(x("packet", lang))}</h2>')
    for key, lab in (("owner_decisions", "dec"), ("source_research", "research")):
        items = p[key]; o.append(f'<h3>{e(x(lab, lang))} ({len(items)})</h3>')
        if not items:
            o.append(f'<p class="mut">{e(x("none", lang))}</p>'); continue
        rows = []
        for it in items:
            alts = ", ".join(str(TV.tr(a_.get("label"), lang)) for a_ in it["alternatives"]) or "—"
            go = f'<a href="{e(K.href(it["review_link"]["path"], lang, {"matter": it["review_link"]["matter"]}))}">{e(x("go", lang))}</a>'
            rows.append([e(TV.tr(it.get("text"), lang)), e(x("pending", lang)), e(alts), e(TV.tr(it.get("consequence_in_domain"), lang) or "—"), go])
        o.append(K.table(x(lab, lang), [x("q", lang), "", x("alts", lang), x("conseq", lang), ""], rows, numeric_from=9))
    o.append(f'<details><summary>{e(x("map", lang))}</summary>' + K.table(x("map", lang), [x("cid", lang), x("kind", lang), x("ref", lang)], [[e(c["id"]), e(c["kind"]), e(_ref_txt(c, lang))] for c in b["claims"]], numeric_from=9) + "</details>")
    o.append(f'<details><summary>{e(x("sources", lang))}</summary><ul>' + "".join(f'<li>{e(s_.get("title") or s_.get("url"))}{" · " + e(s_.get("available_at")) if s_.get("available_at") else ""}</li>' for s_ in b["sources"]) + "</ul></details>")
    tid = b["thesis"]["id"]; v = b["thesis"]["version"]
    _cx = _contexts(desk, tid, v)
    if _cx is not None:
        from v9.delta import evidence_view as EV
        o.append(EV.context_html(_cx, lang))
    try:                                                                         # R03-27 W05 d: connected records (live; outside the pinned brief)
        from v9.delta import brief_links as BL
        _sp = TV.store_for(desk).get(tid, v)["spec"]; o.append(BL.html(desk, tid, v, lang, base_tid=((_sp.get("authoring") or {}).get("base") or {}).get("thesis_id")))
    except DeltaRefusal:
        pass
    _evlab = "Éléments de preuve et registre des sources" if lang == "fr" else "Evidence and source ledger"
    o.append(f'<p class="noprint"><a href="{e(K.href("/thesis/evidence", lang, {"company": tkr, "tid": tid, "v": v}))}">{e(_evlab)}</a></p>')
    o.append(f'<p class="mut">{e(x("review", lang))}</p><p class="noprint"><a href="{e(K.href("/thesis/brief.json", lang, {"company": tkr, "tid": tid, "v": v}))}">{e(x("dl", lang))}</a> · <a href="{e(K.href("/thesis/brief", lang, {"company": tkr, "tid": tid, "v": v, "print": "1"}))}">{e(x("print", lang))}</a></p>')
    printable = q.get("print", [""])[0] == "1"
    return K.shell(lang, x("title", lang) + f" — {tid} v{v}", "thesis", "".join(o), {"company": tkr, "tid": tid, "v": v}, tkr, printable=printable)

# R03-43 xl: French typography (’ and U+00A0 before ; : ! ?) of this module's French display tables; keys, codes and stored records unchanged
from v9.delta import frtypo as _frtypo  # noqa: E402
_frtypo.fr_tables(X)
