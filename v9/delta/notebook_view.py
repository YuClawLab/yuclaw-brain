"""Private ETF exposure notebook page (R03-6 N2): /notebook (list + new), /notebook?nb=NB-1[&v=] (saved, reopened
unchanged), /notebook?f1=..&w1=..&total=.. (unsaved preview), POST /notebook/save (CSRF). No script; EN/FR switch keeps
the notebook id/version or the preview inputs; numbers are formatted per language but never changed."""
from __future__ import annotations

import hashlib
import itertools
from decimal import Decimal as D

from v9.delta import desk as K, etf as E, notebook as N
from v9.delta.contracts import DeltaRefusal

X = {"en": {
    "title": "ETF exposure notebook", "banner": "Private research notebook. Weights are hypothetical research inputs — not an account, ownership or a recommendation.",
    "saved": "Saved notebooks", "none": "No notebook saved yet.", "new": "New notebook (up to three verified TSX/CAD funds)", "fund": "Fund", "weight": "Research weight %",
    "total": "Declared total %", "question": "Your question", "cutoff": "Information cutoff", "preview": "Preview", "save": "Save as notebook", "save_v": "Save as new version",
    "unsaved": "Unsaved preview — nothing is stored until you save.", "funds": "Selected funds", "basis": "Basis", "date": "Snapshot date", "comp": "Coverage", "structure": "Structure",
    "ORDINARY_HOLDINGS": "ordinary holdings", "SPONSOR_LOOK_THROUGH": "sponsor look-through (never added)", "SWAP_REFERENCE": "swap reference exposure (not holdings)",
    "COMPLETE": "complete file", "PARTIAL": "partial table", "combined": "Basket exposure by basis", "issuer": "Issuer", "exposure": "Basket weight %", "conditions": "Company conditions",
    "COMBINED_SAME_DATE": "Same snapshot date: combined per basis.", "SIDE_BY_SIDE_ONLY": "Shown side by side only", "NO_WEIGHTS": "No research weights entered", "REFUSED_MISSING_SNAPSHOT": "Not combined",
    "cat_known": "known issuers", "cat_unmatched": "identity not matched", "cat_cash": "cash and other", "cat_held": "held fund lines (not looked through)", "cat_not": "not shown in the table",
    "cat_res": "sponsor file rounding residual", "alloc": "allocated to this basis", "cov": "Condition coverage", "cov_l": "{b}: linked {l}% · evaluated {e}% · owner-reviewed {o}% of the basket",
    "cov_note": "Coverage means a company condition exists for those issuers. It is not ETF loss, return attribution, correlation or a diversification forecast; no funding gap is multiplied by an ETF weight.",
    "matrix": "Issuer by fund and basis (sponsor weights %)", "open": "open", "fails_at": "fails at", "holds": "holds", "fails": "fails", "unres": "unresolved",
    "overlap": "Pairwise overlap", "ov_ok": "{a}–{b}: {p}% (same date {d}, complete, physical)", "ov_no": "{a}–{b}: not computed — {r}", "next": "next source",
    "stale": "A newer draft is available: {w}. Your notebook and its weights are unchanged; reopen the thesis to review.", "limits": "Limits", "orig": "original text",
    "class_ns": "class not stated", "after_cut": "Snapshot dated after your cutoff", "bound": "Bound to", "lead_combined": "{n} issuers with a dated sponsor weight; condition coverage below.",
    "back": "All notebooks"},
    "fr": {
    "title": "Carnet d'exposition aux FNB", "banner": "Carnet de recherche privé. Les pondérations sont des hypothèses de recherche — pas un compte, une propriété ni une recommandation.",
    "saved": "Carnets enregistrés", "none": "Aucun carnet enregistré.", "new": "Nouveau carnet (jusqu'à trois FNB TSX/CAD vérifiés)", "fund": "FNB", "weight": "Pondération de recherche %",
    "total": "Total déclaré %", "question": "Votre question", "cutoff": "Date limite d'information", "preview": "Aperçu", "save": "Enregistrer le carnet", "save_v": "Enregistrer une nouvelle version",
    "unsaved": "Aperçu non enregistré — rien n'est conservé avant l'enregistrement.", "funds": "FNB choisis", "basis": "Base", "date": "Date de l'instantané", "comp": "Couverture", "structure": "Structure",
    "ORDINARY_HOLDINGS": "avoirs ordinaires", "SPONSOR_LOOK_THROUGH": "transparence du promoteur (jamais additionnée)", "SWAP_REFERENCE": "exposition de référence du swap (pas des avoirs)",
    "COMPLETE": "fichier complet", "PARTIAL": "tableau partiel", "combined": "Exposition du panier par base", "issuer": "Émetteur", "exposure": "Poids dans le panier %", "conditions": "Conditions de société",
    "COMBINED_SAME_DATE": "Même date d'instantané : combiné par base.", "SIDE_BY_SIDE_ONLY": "Présentés côte à côte seulement", "NO_WEIGHTS": "Aucune pondération de recherche saisie", "REFUSED_MISSING_SNAPSHOT": "Non combiné",
    "cat_known": "émetteurs connus", "cat_unmatched": "identité non appariée", "cat_cash": "trésorerie et autres", "cat_held": "lignes de fonds détenus (sans transparence)", "cat_not": "non présenté dans le tableau",
    "cat_res": "écart d'arrondi du fichier du promoteur", "alloc": "affecté à cette base", "cov": "Couverture des conditions", "cov_l": "{b} : liées {l} % · évaluées {e} % · revues par le propriétaire {o} % du panier",
    "cov_note": "La couverture signifie qu'une condition de société existe pour ces émetteurs. Ce n'est ni une perte du FNB, ni une attribution de rendement, ni une corrélation, ni une prévision de diversification ; aucun déficit de financement n'est multiplié par un poids de FNB.",
    "matrix": "Émetteur par FNB et par base (poids du promoteur %)", "open": "ouvrir", "fails_at": "échoue à", "holds": "tient", "fails": "échoue", "unres": "non résolu",
    "overlap": "Chevauchement par paire", "ov_ok": "{a}–{b} : {p} % (même date {d}, complet, physique)", "ov_no": "{a}–{b} : non calculé — {r}", "next": "prochaine source",
    "stale": "Une ébauche plus récente est disponible : {w}. Votre carnet et ses pondérations sont inchangés ; rouvrez la thèse pour l'examiner.", "limits": "Limites", "orig": "texte original",
    "class_ns": "catégorie non précisée", "after_cut": "Instantané daté après votre date limite", "bound": "Lié à", "lead_combined": "{n} émetteurs avec un poids daté du promoteur ; couverture des conditions ci-dessous.",
    "back": "Tous les carnets"}}
LIMITS_FR = {N.LIMITS[0]: "Les pondérations sont des hypothèses de recherche, pas des avoirs d'un compte, une propriété ni une recommandation.",
             N.LIMITS[1]: "Avoirs ordinaires, transparence du promoteur et exposition de référence d'un swap sont des bases distinctes, jamais additionnées.",
             N.LIMITS[2]: "Les tableaux partiels ne sont pas remis à l'échelle ; le reste non publié apparaît comme « non présenté ».",
             N.LIMITS[3]: "Des instantanés de dates différentes sont présentés côte à côte ; ils ne sont jamais combinés en une exposition exacte.",
             N.LIMITS[4]: "La couverture des conditions n'est ni une perte du FNB, ni une attribution de rendement, ni une corrélation, ni une prévision de diversification."}
REASON_FR = [("snapshot dates differ", "les dates des instantanés diffèrent"), ("not a contemporaneous exact combined exposure", "pas une exposition combinée exacte et contemporaine"),
             ("no research weights were entered: the matrix is shown per fund only", "aucune pondération de recherche saisie : la matrice est présentée par FNB seulement"),
             ("no dated table for", "aucun tableau daté pour"), ("snapshot", "instantané"), ("no holdings", "aucun avoir"), ("structure", "structure"),
             ("(economic exposure is not ordinary holdings)", "(l'exposition économique n'est pas un avoir ordinaire)"), ("different snapshot dates", "dates d'instantané différentes"),
             ("complete holdings file (not in the packet)", "fichier complet des avoirs (absent du paquet)"),
             ("fund financial statements (the page lists a 2026 Interim Report) for collateral and swap positions — not retrieved", "états financiers du fonds (la page mentionne un rapport intermédiaire 2026) pour la garantie et les positions de swap — non récupérés")]


STRUCT = {"en": {"physical_equity": "physical", "synthetic_total_return_swap": "synthetic (swap)", "covered_call_equity": "covered call", "physical_unknown": "physical?"},
          "fr": {"physical_equity": "physique", "synthetic_total_return_swap": "synthétique (swap)", "covered_call_equity": "options d'achat couvertes", "physical_unknown": "physique ?"}}


def x(k, lang):
    return X["fr" if lang == "fr" else "en"][k]


def rfr(s, lang):
    if lang != "fr" or not s:
        return s or ""
    for a, b in REASON_FR:
        s = s.replace(a, b)
    return s.replace("PARTIAL", "PARTIEL").replace("COMPLETE", "COMPLET")


def _n(v, lang):
    if v is None:
        return "—"
    d = D(str(v)).normalize(); dp = min(3, max(0, -d.as_tuple().exponent))
    return K.num(v, lang, dp)


def _g(q, k):
    return (q.get(k, [""])[0] or "").strip()


def store_for(desk):
    return N.NotebookStore(desk.root / "notebooks")


def _catalog(desk):
    from v9.delta import canada_view as CV
    cur = (desk.root / "canada" / "CURRENT.txt").read_text().strip()
    return CV.catalog(desk), cur


def from_query(desk, q) -> dict:
    cat, cur = _catalog(desk)
    funds = [{"ticker": _g(q, f"f{i}").upper(), "weight": _g(q, f"w{i}") or None} for i in (1, 2, 3) if _g(q, f"f{i}")]
    nb = {"schema": N.SCHEMA, "funds": funds, "declared_total": _g(q, "total") or None, "cutoff": _g(q, "cut") or None,
          "question": {"text": _g(q, "qq"), "lang": _g(q, "ql") or "en"} if _g(q, "qq") else None,
          "catalog": {"file": cur, "digest": hashlib.sha256((desk.root / "canada" / cur).read_bytes()).hexdigest()}}
    return nb


def bindings(desk, nb, cat):
    view = N.build(nb, cat, N.conditions_from_desk(desk.root, cat))
    return {c["thesis_id"]: {"version": c["version"], "spec_digest": c["spec_digest"]} for m in view["matrix"] for c in m["conditions"]}


def v_notebook(desk, lang, q, csrf=None) -> bytes:
    e = K.esc; cat, cur = _catalog(desk); st = store_for(desk); o = [f'<p class="banner">{e(x("banner", lang))}</p>']
    nbid = _g(q, "nb"); keep = {}
    try:
        if nbid:
            v_ = _g(q, "v"); nb = st.get(nbid, int(v_) if v_.isdecimal() else None); keep = {"nb": nbid, "v": str(nb["version"])}
        elif _g(q, "f1"):
            nb = from_query(desk, q); keep = {k: _g(q, k) for k in ("f1", "w1", "f2", "w2", "f3", "w3", "total", "cut", "qq", "ql") if _g(q, k)}
            o.append(f'<p class="flash" role="status">{e(x("unsaved", lang))}</p>')
        else:
            nb = None
        if nb is not None:
            o.append(render(desk, nb, cat, cur, lang))
            if csrf:
                hid = "".join(f'<input type="hidden" name="{e(k)}" value="{K.esc_exact(v)}">' for k, v in (keep if not nbid else {}).items())
                if not nbid:
                    o.append(f'<form method="post" action="/notebook/save?lang={e(lang)}" class="noprint"><input type="hidden" name="csrf" value="{K.esc_exact(csrf)}">{hid}<button type="submit">{e(x("save", lang))}</button></form>')
    except DeltaRefusal as exc:
        o.append(f'{K.refusal_html(exc, lang)}')
    ids = st.ids()
    o.append(f'<section aria-labelledby="h-nbl"><h2 id="h-nbl">{e(x("saved", lang))}</h2>' + ("<ul>" + "".join(
        f'<li><a href="{e(K.href("/notebook", lang, {"nb": i}))}">{e(i)}</a> — {e(", ".join(f["ticker"] + (" " + f["weight"] + " %" if f.get("weight") else "") for f in st.get(i)["funds"]))} (v{e(st.get(i)["version"])})</li>' for i in ids) + "</ul>" if ids else f'<p>{e(x("none", lang))}</p>') + "</section>")
    def sel(i):
        cur_ = _g(q, "f%d" % i).upper()
        return '<option value=""></option>' + "".join('<option value="%s"%s>%s</option>' % (e(t), " selected" if t == cur_ else "", e(t)) for t in sorted(cat["etfs"]))
    rows = "".join('<label>%s %d<br><select name="f%d">%s</select></label><label>%s %d<br><input name="w%d" inputmode="decimal" value="%s"></label>'
                   % (e(x("fund", lang)), i, i, sel(i), e(x("weight", lang)), i, i, e(_g(q, "w%d" % i))) for i in (1, 2, 3))
    o.append(f'{K.prg_open("/notebook", lang, cls="noprint")}<input type="hidden" name="lang" value="{K.esc_exact(lang)}"><fieldset><legend>{e(x("new", lang))}</legend><div class="grid">{rows}'
             f'<label>{e(x("total", lang))}<br><input name="total" inputmode="decimal" value="{K.esc_exact(_g(q, "total") or "100")}"></label>'
             f'<label>{e(x("cutoff", lang))}<br><input name="cut" value="{K.esc_exact(_g(q, "cut"))}" placeholder="YYYY-MM-DD"></label>'
             f'<label>{e(x("question", lang))}<br><input name="qq" value="{K.esc_exact(_g(q, "qq"))}"></label><input type="hidden" name="ql" value="{K.esc_exact(lang)}"></div>'
             f'<p><button type="submit">{e(x("preview", lang))}</button></p></fieldset></form>')
    return K.shell(lang, x("title", lang), "canada", "".join(o), keep, None)


def render(desk, nb, cat, cur, lang) -> str:
    e = K.esc; conds = N.conditions_from_desk(desk.root, cat); v = N.build(nb, cat, conds); o = []
    qn = nb.get("question") or {}
    if qn.get("text"):
        lab = f' <span class="mut">({x("orig", lang)}, {qn.get("lang")})</span>' if qn.get("lang") != lang else ""
        o.append(f'<h2>{e(qn["text"])}{lab}</h2>')
    else:
        o.append(f'<h2>{e(x("title", lang))}{(" " + e(nb.get("notebook_id")) + " v" + e(nb.get("version"))) if nb.get("notebook_id") else ""}</h2>')
    for s_ in N.staleness(nb, desk.root, cur):
        what = f'{s_["thesis_id"]} v{s_["available_version"]} (v{s_["bound_version"]})' if s_["kind"] == "THESIS" else f'{s_["available"]} ({s_["bound"]})'
        o.append(f'<p class="banner">{e(x("stale", lang).format(w=what))}</p>')
    cb = v["combined"]; st_ = cb["status"]
    if st_ == "COMBINED_SAME_DATE":
        n_ = len({i["issuer"] for b in cb["bases"].values() for i in b["issuers"]})
        o.append(f'<p><span class="tag">{e(x(st_, lang))}</span> {e(x("lead_combined", lang).format(n=n_))}</p>')
    else:
        o.append(f'<p><span class="tag">{e(x(st_, lang))}</span> {e(rfr(cb.get("reason"), lang))}</p>')
        for t, ns in (cb.get("next_source") or {}).items():
            o.append(f'<p class="mut">{e(t)} — {e(x("next", lang))}{_frtypo.colon(lang)} {e(rfr(ns, lang))}</p>')
    if v["snapshot_after_cutoff"]:
        o.append(f'<p class="flash">{e(x("after_cut", lang))}{_frtypo.colon(lang)} {e(", ".join(v["snapshot_after_cutoff"]))}</p>')
    frows = []
    for f in v["funds"]:
        for b in f["bases"]:
            frows.append([e(f["ticker"]), e(_n(f["weight"], lang) if f["weight"] else "—"), e(STRUCT["fr" if lang == "fr" else "en"].get(f["structure"], f["structure"])), e(x(b["basis"], lang)), e(b["as_of"] or "—"),
                          e(f'{x(b["completeness"], lang)} · {_n(b["shown_total"], lang)} %')])
    o.append(K.table(x("funds", lang), [x("fund", lang), x("weight", lang), x("structure", lang), x("basis", lang), x("date", lang), x("comp", lang)], frows, numeric_from=9))
    if st_ == "COMBINED_SAME_DATE":
        for basis, r in cb["bases"].items():
            irows = [[e(i["name"]), e(_n(i["weight"], lang)), _cond_links(conds.get(i["issuer"].split("#")[0], []) if "#" not in i["issuer"] else [], lang, desk)] for i in r["issuers"][:15]]
            cats = [("cat_known", r["known"]), ("cat_unmatched", r["unmatched"]), ("cat_cash", r["cash_other"]), ("cat_held", r["held_fund"]), ("cat_not", r["not_shown"]), ("cat_res", r["file_residual"])]
            irows += [[f'<em>{e(x(k, lang))}</em>', e(_n(val, lang)), ""] for k, val in cats if D(val) != 0 or k == "cat_known"]
            irows.append([f'<strong>{e(x("alloc", lang))}</strong>', f'<strong>{e(_n(r["allocation"], lang))}</strong>', ""])
            o.append(K.table(f'{x("combined", lang)} — {x(basis, lang)} ({", ".join(r["funds"])}, {v["dates"][0]}, {x(r["completeness"], lang)})', [x("issuer", lang), x("exposure", lang), x("conditions", lang)], irows))
        o.append(f'<h3>{e(x("cov", lang))}</h3><ul>' + "".join(f'<li>{e(x("cov_l", lang).format(b=x(b, lang), l=_n(r["coverage"]["linked"], lang), e=_n(r["coverage"]["evaluated"], lang), o=_n(r["coverage"]["owner_reviewed"], lang)))}</li>' for b, r in cb["bases"].items())
                 + f'</ul><p class="mut">{e(x("cov_note", lang))}</p>')
    # matrix
    cols = v["columns"]; dates_ = {b["fund"] + ":" + b["basis"]: b["as_of"] for f in v["funds"] for b in f["bases"]}
    mrows = [[e(m["name"].replace("— class not stated", "— " + x("class_ns", lang)))] + [e(_n(m["cells"][c], lang) if m["cells"][c] is not None else "·") for c in cols] + [_cond_links(m["conditions"], lang, desk)] for m in v["matrix"]]
    o.append(f'<details{" open" if st_ != "COMBINED_SAME_DATE" else ""}><summary>{e(x("matrix", lang))}</summary>' +
             K.table(x("matrix", lang), [x("issuer", lang)] + [f'{c.split(":")[0]} · {x(c.split(":")[1], lang)} ({dates_[c]})' for c in cols] + [x("conditions", lang)], mrows, numeric_from=1) + "</details>")
    # pairwise overlap (existing engine; refused with reasons)
    ov = []
    for a, b in itertools.combinations([f["ticker"] for f in v["funds"]], 2):
        r = E.overlap(cat["etfs"][a], cat["etfs"][b], cat.get("issuer_keys", {}))
        ov.append(f'<li>{e(x("ov_ok", lang).format(a=a, b=b, p=_n(r["overlap_percent"], lang), d=r["as_of"]) if r["status"] == "COMPUTED" else x("ov_no", lang).format(a=a, b=b, r=rfr("; ".join(r["reasons"]), lang)))}</li>')
    if ov:
        o.append(f'<h3>{e(x("overlap", lang))}</h3><ul>' + "".join(ov) + "</ul>")
    o.append(_coverage_section(desk, nb, cat, v, lang))
    o.append(f'<p class="mut">{e(x("bound", lang))}{_frtypo.colon(lang)} {e((nb.get("catalog") or {}).get("file") or cur)}{(" · " + e(x("cutoff", lang)) + " " + e(nb["cutoff"])) if nb.get("cutoff") else ""}</p>')
    o.append(f'<details><summary>{e(x("limits", lang))}</summary><ul>' + "".join(f"<li>{e(LIMITS_FR.get(l_, l_) if lang == 'fr' else l_)}</li>" for l_ in v["limits"]) + "</ul></details>")
    return "".join(o)


COV_T = {"en": {"cov": "What this research covers, and what it does not", "parts": "Of 100 units of this fund (this basis, this date)", "cat": {"modeled_evaluated": "issuer with an evaluated company question", "linked_not_evaluated": "linked question not evaluated", "known_unmodeled": "known issuer, no question on the desk", "unmatched_identity": "identity not matched", "cash_other": "cash and other", "held_fund_position": "held fund position (not looked through)", "not_shown": "not shown by the sponsor (unobserved)", "file_residual": "sponsor file rounding"}, "fund": "Fund", "basis": "Basis", "date": "As of", "dim": "A linked issuer, a modeled question, a source-reviewed fact and an owner decision are different things.", "noret": "A company funding result is not a fund return prediction; a changed draft changes neither the weight nor the fund.", "ov": "What can be said about overlap", "ex": "overlap on the declared measure", "lo": "at least", "hi": "at most, under the stated assumptions", "nd": "not determined", "asm": "Assumptions: complete 100-unit long-only tables, observed weights exact.", "next": "Missing sources that would tighten this", "changed": "Linked questions that changed since this notebook was bound", "dl": "Download coverage (JSON)"},
         "fr": {"cov": "Ce que cette recherche couvre, et ce qu'elle ne couvre pas", "parts": "Sur 100 unités de ce fonds (cette base, cette date)", "cat": {"modeled_evaluated": "émetteur avec une question évaluée", "linked_not_evaluated": "question liée non évaluée", "known_unmodeled": "émetteur connu, aucune question au bureau", "unmatched_identity": "identité non rapprochée", "cash_other": "espèces et autres", "held_fund_position": "position en fonds détenue (sans transparence)", "not_shown": "non présenté par le gestionnaire (non observé)", "file_residual": "arrondi du fichier du gestionnaire"}, "fund": "Fonds", "basis": "Base", "date": "Au", "dim": "Un émetteur lié, une question modélisée, un fait vérifié et une décision du propriétaire sont des choses distinctes.", "noret": "Un résultat de financement de société n'est pas une prévision de rendement du fonds ; un brouillon modifié ne change ni le poids ni le fonds.", "ov": "Ce qu'on peut dire du chevauchement", "ex": "chevauchement selon la mesure déclarée", "lo": "au moins", "hi": "au plus, selon les hypothèses indiquées", "nd": "non déterminé", "asm": "Hypothèses : tableaux complets de 100 unités, positions longues seulement, poids observés exacts.", "next": "Sources manquantes qui préciseraient ceci", "changed": "Questions liées modifiées depuis la liaison de ce carnet", "dl": "Télécharger la couverture (JSON)"}}


def _frd(s_, lang):
    if lang != "fr":
        return s_
    from v9.delta.i18n_fr import fr as _fr
    return _fr(s_)


def _coverage_section(desk, nb, cat, v, lang) -> str:
    from v9.delta import coverage as CV_
    e = K.esc; T_ = COV_T["fr" if lang == "fr" else "en"]; r = CV_.analyse(v, cat); o = [f'<section aria-labelledby="h-cov"><h3 id="h-cov">{e(T_["cov"])}</h3><p class="mut">{e(T_["dim"])}</p>']
    keys = ["modeled_evaluated", "linked_not_evaluated", "known_unmodeled", "unmatched_identity", "cash_other", "held_fund_position", "not_shown", "file_residual"]
    rows = [[e(d["fund"]), e(x(d["basis"], lang)), e(d["as_of"] or "—")] + [e(_n(d["parts"][k], lang)) for k in keys] for d in r["decompositions"]]
    o.append(K.table(T_["parts"], [T_["fund"], T_["basis"], T_["date"]] + [T_["cat"][k] for k in keys], rows, numeric_from=3))
    if r["pairs"]:
        li = []
        for p in r["pairs"]:
            if p["status"] == "EXACT_ON_DECLARED_MEASURE":
                li.append(f'{p["a"]} / {p["b"]}: {T_["ex"]} {_n(p["value"], lang)} ({p.get("as_of")})')
            else:
                bd = p.get("bounded") or {}
                if bd.get("lower_bound") is not None:
                    li.append(f'{p["a"]} / {p["b"]}: {T_["lo"]} {_n(bd["lower_bound"], lang)}' + (f', {T_["hi"]} {_n(bd["upper_bound"], lang)}' if bd.get("upper_bound") else ""))
                else:
                    li.append(f'{p["a"]} / {p["b"]}: {T_["nd"]} ({rfr("; ".join(p.get("existing_engine_reasons") or []), lang)})')
        o.append(f'<h4>{e(T_["ov"])}</h4><ul>' + "".join(f"<li>{e(l_)}</li>" for l_ in li) + f'</ul><p class="mut">{e(T_["asm"])}</p>')
    o.append(f'<h4>{e(T_["next"])}</h4><ul>' + "".join(f'<li>{e(_frd(n["detail"], lang))}</li>' for n in r["next_source_requests"]) + "</ul>")
    ch = CV_.linked_changes(v, nb, desk.root)
    if ch:
        o.append(f'<h4>{e(T_["changed"])}</h4><ul>' + "".join(f'<li>{e(c["issuer"])}: {e(c["thesis_id"])} v{e(c["bound_version"])} → v{e(c["current_version"])}. {e(c["effect"])}</li>' for c in ch) + "</ul>")
    o.append(f'<p class="mut">{e(T_["noret"])}</p></section>')
    return "".join(o)


def _cond_links(cs, lang, desk=None):
    e = K.esc; out = []
    for c in cs:
        p = {"company": c["entity"], "tid": c["thesis_id"], "v": str(c["version"])}
        if c.get("stress_id"):
            p["gs"] = c["stress_id"]
        st = {"HOLDS": x("holds", lang), "FAILS": x("fails", lang)}.get(c["status"], x("unres", lang))
        tail = f' ({x("fails_at", lang)} {c["first_failure"]})' if c.get("first_failure") else ""
        out.append(f'<a href="{e(K.href("/thesis", lang, p))}{"#ts" if c.get("stress_id") else ""}">{e(c["thesis_id"])} v{e(c["version"])}</a>: {e(st + tail)}')
    if cs and desk is not None:
        from v9.delta import review_view as RV
        ml = RV.matter_links(desk, cs[0]["entity"], lang)
        if ml:
            out.append(("dossiers de revue\u00a0: " if lang == "fr" else "review records: ") + ml)
    return "<br>".join(out) or "—"


def save(desk, form) -> dict:
    q = {k: [form.get(k, "")] for k in ("f1", "w1", "f2", "w2", "f3", "w3", "total", "cut", "qq", "ql")}
    nb = from_query(desk, q); cat, _ = _catalog(desk)
    nb["bindings"] = bindings(desk, nb, cat)
    return store_for(desk).save(nb, cat, note="customer saved the notebook")

# R03-43 xl: French typography (’ and U+00A0 before ; : ! ?) of this module's French display tables; keys, codes and stored records unchanged
from v9.delta import frtypo as _frtypo  # noqa: E402
_frtypo.fr_tables(X, STRUCT, COV_T)
_frtypo.fr_values(LIMITS_FR, REASON_FR)
