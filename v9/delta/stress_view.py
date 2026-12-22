"""Thesis-page view of the timing-aware stress grid and recovery comparison (R03-6 N1), plus the fictional reference page.
No script: every cell is a link (keyboard reachable, aria-current on the selection); every value escaped; EN/FR keep the
same selection because the selection lives in the query (gx, gy, gc, gs)."""
from __future__ import annotations

import json
from decimal import Decimal as D

from v9.delta import desk as K, stress as S, thesis as T, thesis_fixtures as F
from v9.delta.contracts import DeltaRefusal

X = {"en": {
    "h": "Timing stress: the first missed payment, not only the final balance", "lead": "{h} of {n} tested combinations hold; {f} fail.",
    "lead_partial": "Partial run: {e} of {t} combinations evaluated ({why}); the other cells are not evaluated and are not passing.",
    "counts": "Counts of tested cases, not probabilities; nothing is claimed between or beyond the listed values.",
    "minimal": "Smallest failing combinations among the tested points (componentwise, listed order = more stress)", "uncertain": "minimality not certain: a smaller point was not evaluated",
    "x": "Columns", "y": "Rows", "fixed": "Held at", "choose": "Choose the two stressed inputs", "show": "Show", "cell": "Selected combination",
    "first": "First failure", "minpay": "Lowest resources at a tested payment date", "terminal": "End of the window", "none_fail": "no checkpoint fails",
    "no_pay": "no dated payment checkpoint in this case (annual period ends only)", "alts": "Tested allocations at this payment date (tested alternatives, not bounds)",
    "dated": "Payments dated inside the failing period", "replay": "Independent replay of this cell", "rec": "Recovery alternatives (declared levers, conditional scenarios)",
    "lever": "Lever", "kind": "Kind", "changed": "Changed inputs", "result": "Result", "deficit": "Earliest deficit", "minm": "Lowest margin", "termm": "End margin", "why": "Why / binding",
    "pareto": "Not dominated on lowest margin and end margin (the only two dimensions compared; amounts and dates are not combined into a score)",
    "rec_note": "These are conditional scenarios, not recommended corporate actions. A later inflow cannot erase an earlier missed payment; an unknown prerequisite stays unknown.",
    "no_levers": "No recovery levers are saved for this request.", "dl": "Download this selection (inputs, witness and recovery, JSON)", "save": "Save this stress request",
    "saved": "Saved request", "margin_u": "margin", "assumed": "assumes", "observed": "observed", "holds": "holds", "fails": "fails",
    "HOLDS": "holds", "FAILS": "fails", "UNRESOLVED": "unresolved", "NOT_EVALUATED": "not evaluated", "EXCLUDED": "excluded", "REFUSED": "refused",
    "RESTORES_IN_THIS_CASE": "restores the condition in this case", "RESTORES_ONLY_IF_ASSUMPTION_HOLDS": "restores it only if the assumed prerequisites hold",
    "NOT_SUFFICIENT": "not sufficient", "SEPARATE_POLICY_SCENARIO": "separate policy scenario — not evaluated as a cure", "UNSUPPORTED_FOR_THIS_CASE": "not supported for this case",
    "BLOCKED_UNKNOWN": "blocked — prerequisite unknown", "ADDITIONAL_OPERATING_CASH": "additional operating cash", "ELIGIBLE_RELEASE": "eligible release",
    "DEFER_DISCRETIONARY": "assumed deferral of discretionary spending", "ADVANCE_RECEIPT": "earlier receipt", "NEW_FINANCING": "new financing", "RESCHEDULE_OBLIGATION": "part of a dated payment moved later (needs a cited right or a hypothetical binding)",
    "REPRODUCED": "reproduced (same inputs, same result)", "NOT_REPRODUCED": "NOT reproduced",
    "fx_title": "Fictional reference: timing stress and recovery", "fx_banner": "FICTIONAL reference cases — not any real company; they test the engine, not a market.",
    "fx_grid": "Case 1 — release 140: margin = 30 − x − y", "fx_timing": "Case 2 — dated receipts and payments",
    "fx_order": "Same-day convention: receipts are available before payments on the same date (stated, not observed).",
    "date": "Date", "receipts": "Receipts", "payments": "Payments", "res_after": "Resources after the date", "at_pay": "At the payment", "neg": "A negative value is a modeled unmet funding requirement, not a bank balance.",
    "base": "Base", "status": "Status", "alloc": "Allocation", "end": "end", "base_fails": "The unstressed base point (first listed values) already fails: the grid shows how far it fails under more stress, not what breaks it.",
    "first_fails": "The first listed point ({point}) already fails, but it is not the thesis base: the base case {base_state}. The grid starts from the first listed value of each input, not from the base.",
    "base_holds": "holds", "base_fails_word": "does not hold", "base_unknown": "is not determined here",
    "order_bad": "Listed order check (tested cells only): the lowest margin rises along the listed values of {axis} ({v1}: {m1} → {v2}: {m2}). The request declares the listed order as increasing stress, so for this input the ★ cells are not the least stress that breaks the thesis; read the failing cells in the grid instead.",
    "held_h": "Inputs held fixed (listed values only)", "held_not_base": "{axis} is held at {v}, which is not its thesis base value ({b})."},
    "fr": {
    "h": "Stress de calendrier : le premier paiement manqué, pas seulement le solde final", "lead": "{h} des {n} combinaisons testées tiennent ; {f} échouent.",
    "lead_partial": "Exécution partielle : {e} des {t} combinaisons évaluées ({why}) ; les autres cellules ne sont pas évaluées et ne sont pas réussies.",
    "counts": "Nombres de cas testés, pas des probabilités ; rien n'est affirmé entre les valeurs listées ni au-delà.",
    "minimal": "Plus petites combinaisons en échec parmi les points testés (composante par composante, ordre listé = plus de stress)", "uncertain": "minimalité incertaine : un point plus petit n'a pas été évalué",
    "x": "Colonnes", "y": "Lignes", "fixed": "Maintenu à", "choose": "Choisir les deux variables stressées", "show": "Afficher", "cell": "Combinaison choisie",
    "first": "Premier échec", "minpay": "Ressources les plus basses à une date de paiement testée", "terminal": "Fin de la fenêtre", "none_fail": "aucun point de contrôle n'échoue",
    "no_pay": "aucun point de contrôle de paiement daté dans ce cas (fins de période annuelles seulement)", "alts": "Répartitions testées à cette date de paiement (variantes testées, pas des bornes)",
    "dated": "Paiements datés dans la période en échec", "replay": "Rejeu indépendant de cette cellule", "rec": "Options de rétablissement (leviers déclarés, scénarios conditionnels)",
    "lever": "Levier", "kind": "Type", "changed": "Variables modifiées", "result": "Résultat", "deficit": "Premier déficit", "minm": "Marge la plus basse", "termm": "Marge finale", "why": "Pourquoi / contrainte",
    "pareto": "Non dominés sur la marge la plus basse et la marge finale (les deux seules dimensions comparées ; montants et dates ne sont pas combinés en un score)",
    "rec_note": "Ce sont des scénarios conditionnels, pas des actions recommandées à la société. Une entrée ultérieure n'efface pas un paiement manqué plus tôt ; une condition inconnue reste inconnue.",
    "no_levers": "Aucun levier de rétablissement n'est enregistré pour cette demande.", "dl": "Télécharger cette sélection (variables, témoin et rétablissement, JSON)", "save": "Enregistrer cette demande de stress",
    "saved": "Demande enregistrée", "margin_u": "marge", "assumed": "suppose", "observed": "observé", "holds": "tient", "fails": "échoue",
    "HOLDS": "tient", "FAILS": "échoue", "UNRESOLVED": "non résolu", "NOT_EVALUATED": "non évalué", "EXCLUDED": "exclu", "REFUSED": "refusé",
    "RESTORES_IN_THIS_CASE": "rétablit la condition dans ce cas", "RESTORES_ONLY_IF_ASSUMPTION_HOLDS": "la rétablit seulement si les conditions supposées sont remplies",
    "NOT_SUFFICIENT": "insuffisant", "SEPARATE_POLICY_SCENARIO": "scénario de politique distinct — non évalué comme remède", "UNSUPPORTED_FOR_THIS_CASE": "non pris en charge pour ce cas",
    "BLOCKED_UNKNOWN": "bloqué — condition inconnue", "ADDITIONAL_OPERATING_CASH": "trésorerie d'exploitation supplémentaire", "ELIGIBLE_RELEASE": "déblocage admissible",
    "DEFER_DISCRETIONARY": "report supposé d'une dépense discrétionnaire", "ADVANCE_RECEIPT": "encaissement anticipé", "NEW_FINANCING": "nouveau financement", "RESCHEDULE_OBLIGATION": "partie d’un paiement daté reportée (exige un droit cité ou une liaison hypothétique)",
    "REPRODUCED": "reproduit (mêmes variables, même résultat)", "NOT_REPRODUCED": "NON reproduit",
    "fx_title": "Référence fictive : stress de calendrier et rétablissement", "fx_banner": "Cas de référence FICTIFS — aucune société réelle ; ils testent le moteur, pas un marché.",
    "fx_grid": "Cas 1 — déblocage 140 : marge = 30 − x − y", "fx_timing": "Cas 2 — encaissements et paiements datés",
    "fx_order": "Convention du même jour : les encaissements sont disponibles avant les paiements à la même date (énoncée, non observée).",
    "date": "Date", "receipts": "Encaissements", "payments": "Paiements", "res_after": "Ressources après la date", "at_pay": "Au paiement", "neg": "Une valeur négative est un besoin de financement non couvert modélisé, pas un solde bancaire.",
    "base": "Base", "status": "Statut", "alloc": "Répartition", "end": "fin", "base_fails": "Le point de base non stressé (premières valeurs listées) échoue déjà : la grille montre l'ampleur de l'échec sous plus de stress, pas ce qui le provoque.",
    "first_fails": "Le premier point listé ({point}) échoue déjà, mais ce n'est pas la base de la thèse : le cas de base {base_state}. La grille part de la première valeur listée de chaque variable, pas de la base.",
    "base_holds": "tient", "base_fails_word": "ne tient pas", "base_unknown": "n'est pas déterminé ici",
    "order_bad": "Contrôle de l'ordre listé (cellules testées seulement) : la marge la plus basse augmente le long des valeurs listées de {axis} ({v1} : {m1} → {v2} : {m2}). La demande déclare l'ordre listé comme un stress croissant ; pour cette variable, les cellules ★ ne sont donc pas le plus petit stress qui fait échouer la thèse : lisez plutôt les cellules en échec de la grille.",
    "held_h": "Variables maintenues fixes (valeurs listées seulement)", "held_not_base": "{axis} est maintenu à {v}, qui n'est pas sa valeur de base dans la thèse ({b})."}}
FRW = {"Operating cash loss": "Perte de trésorerie d’exploitation", "Ineligible capex overrun": "Dépassement d’investissement non admissible", "Separate put": "Put distinct", "Project release R": "Déblocage de projet R",
       "20 of the December receipt arrives by 30 June": "20 de l’encaissement de décembre arrivent au plus tard le 30 juin", "20 of the December receipt arrives on 15 July": "20 de l’encaissement de décembre arrivent le 15 juillet",
       "postpone the June payment": "reporter le paiement de juin", "new borrowing of 20 in June": "nouvel emprunt de 20 en juin", "receipt (fictional)": "encaissement (fictif)", "contractual payment (fictional)": "paiement contractuel (fictif)"}


def x(k, lang):
    return X["fr" if lang == "fr" else "en"][k]


# R03-44 yj: stress.py's fixed English reasons for a lever shown separately or not usable (generated at this request) in French on French pages;
# an engine refusal reason (str(exc)) is shown through the code's French meaning; anything else unchanged
REASON_FR = [(r"^outside the (\S+) condition: shown separately, never as a cure$", "hors de la condition {0} : présenté à part, jamais comme remède"),
             (r"^unsupported lever or missing origin/note$", "levier non pris en charge ou origine/note manquante"),
             (r"^moving a contractual payment needs a cited contractual right \(SOURCE \+ ref\) or an explicitly hypothetical binding$",
              "déplacer un paiement contractuel exige un droit contractuel cité (SOURCE + référence) ou un lien explicitement hypothétique"),
             (r"^annual flows: timing inside a year is an allocation assumption, not a dated receipt$", "flux annuels : le moment dans l'année est une hypothèse de répartition, pas un encaissement daté"),
             (r"^a dividend already declared is payable (\S+) \(period (\S+)\): it is not freely cancellable by a recovery lever$",
              "un dividende déjà déclaré est payable le {0} (période {1}) : il ne peut pas être annulé librement par un levier de redressement")]


def reason_txt(r, lang):
    import re as _re
    if lang != "fr" or not isinstance(r, str):
        return tr(r, lang)
    for pat, fr_ in REASON_FR:
        m = _re.match(pat, r)
        if m:
            return _frtypo.fr(fr_).format(*m.groups())
    m = _re.match(r"^([A-Z][A-Z0-9_]+): ", r)
    return K.reason_text(r, lang) if m else tr(r, lang)


def gen(v, lang):
    """R03-44 yj (R0343-XL-ENGINE-FR): a bilingual sentence GENERATED by stress.py at this request (combination limits, domain, ranking basis,
    not-evaluated reason): the French page sets its template words in French typography; the exported request/result keeps its bytes."""
    if lang == "fr" and isinstance(v, dict) and isinstance(v.get("fr"), str):
        return _frtypo.fr_generated(v["fr"], v.get("en"))
    return tr(v, lang)


def tr(v, lang):
    if isinstance(v, dict):
        return K.L(v, lang)
    if lang == "fr" and isinstance(v, str):
        from v9.delta import thesis_view as TV
        return FRW.get(v) or TV.tr(v, lang)
    return "" if v is None else str(v)


def _n(v, lang):
    if v is None:
        return "—"
    from v9.delta import thesis_view as TV, workspace as w
    if TV._XD.get() or w.is_rational_str(v):                                    # R03-33: a spec/3 value is shown exactly ('p/q' with ≈)
        return TV._nx(v, lang)
    d = D(str(v)).normalize(); dp = min(3, max(0, -d.as_tuple().exponent))
    return K.num(v, lang, dp)


WHY_FR = [(r"^earliest deficit (\S+): shortfall (\S+)$", "premier déficit {0} : manque {1}"), (r"^earliest deficit (\S+): (\S+)$", "premier déficit {0} : {1}"),
          (r"^new financing is a separate policy-enabled scenario, never an automatic cure$", "un nouveau financement est un scénario de politique distinct, jamais un remède automatique"),
          (r"^the condition's policy is (\S+): new financing .*$", "la politique de la condition est {0} : un nouveau financement n'est évalué que comme scénario de politique distinct, jamais comme remède automatique"),
          (r"^CONTRACTUAL_NOT_DEFERRABLE: (\S+) is not a declared discretionary payment.*$", "CONTRACTUAL_NOT_DEFERRABLE : {0} n'est pas un paiement discrétionnaire déclaré ; une obligation contractuelle ne peut pas être reportée"),
          (r"^project_release (\S+) (\S+): BLOCKED_UNKNOWN \((\S+): UNKNOWN\)$", "déblocage de projet {0} {1} : bloqué — condition {2} inconnue"),
          (r"^release_to_unrestricted (\S+) (\S+): BLOCKED_UNKNOWN \((\S+): UNKNOWN\)$", "déblocage vers l'exploitation {0} {1} : bloqué — condition {2} inconnue"),
          (r"^this case has annual flows.*$", "ce cas a des flux annuels : le calendrier d'un encaissement dans une période est une hypothèse de répartition (voir les répartitions testées), pas un encaissement daté à déplacer"),
          (r"^missing inputs: (.*)$", "variables manquantes : {0}"), (r"^prerequisite (\S+): (\S+)$", "condition {0} : {1}")]


def why(s, lang):
    import re
    if lang != "fr":
        return re.sub(r"(?<=: )-?\d+\.\d{4,}$", lambda m: _n(m.group(0), lang), s)
    loc = lambda g_: _n(g_, lang) if re.fullmatch(r"-?\d+(\.\d+)?", g_ or "") else g_
    for pat, out in WHY_FR:
        m = re.match(pat, s)
        if m:
            return out.format(*[loc(g_) for g_ in m.groups()])
    return tr(s, lang)


def _g(q, k):
    return (q.get(k, [""])[0] or "").strip()


def store_for(desk):
    return S.StressStore(desk.root / "theses" / "stress")


def current(desk, tid, spec, case, q):
    """The selected request: a saved one (gs), else the latest saved for this exact spec, else the first two axes. The
    axis choice in the query (gx / gy) previews a new request keeping the saved levers."""
    st = store_for(desk) if desk is not None else None
    saved = st.for_spec(tid, spec.get("spec_digest")) if st else []
    rec = None
    if _g(q, "gs"):
        rec = next((r for r in saved if r["stress_id"] == _g(q, "gs")), None)
        if rec is None:
            raise DeltaRefusal("STRESS", "no saved stress request with that id for this thesis version")
    elif saved:
        rec = saved[-1]
    ax = [a["name"] for a in spec.get("domain", {}).get("axes", [])]
    if len(ax) < 2:
        return None, None
    base = rec["request"] if rec else None
    gx, gy = _g(q, "gx") or (base or {}).get("x") or ax[0], _g(q, "gy") or (base or {}).get("y") or ax[1]
    held = held_from_query(q, ax, gx, gy)                                     # R03-44 yd: the customer chooses the held (fixed) listed values
    if base and gx == base["x"] and gy == base["y"] and all(base["fixed"].get(k) == v for k, v in held.items()):
        return base, rec
    req = S.request(spec, case, x=gx, y=gy, fixed=held or None, levers=(base or {}).get("levers"), thesis_id=tid)
    return req, None


def held_from_query(q, axis_names, gx, gy) -> dict:
    """R03-44 yd: gf_<axis> = a listed value to hold that axis at (S.request refuses an unlisted value: no untested point)."""
    return {k: _g(q, "gf_" + k) for k in axis_names if k not in (gx, gy) and _g(q, "gf_" + k)}


def _base_value(spec, ax):
    """The thesis base value of a domain axis in the axis's own terms ('set': the base value at its paths; 'add': 0), or None."""
    if ax.get("op") == "add":
        return "0"
    if ax.get("op") != "set":
        return None
    vals = set()
    for path in ax.get("paths") or []:
        cur = spec.get("base")
        for part in path.split("."):
            cur = cur.get(part) if isinstance(cur, dict) else None
        vals.add(None if cur is None else str(cur))
    return vals.pop() if len(vals) == 1 else None


def _same(a, b):
    from fractions import Fraction
    try:
        return Fraction(str(a)) == Fraction(str(b))
    except (ValueError, ZeroDivisionError, TypeError):
        return str(a) == str(b)


def order_check(g, req) -> list:
    """R03-44 yd (YD-STRESS-DIR-01): the request DECLARES 'listed order = increasing stress'; the tested cells can contradict it.
    For each stressed axis, the first adjacent pair of evaluated cells (other axis equal) whose lowest margin RISES along the listed
    order. Tested cells only; an axis with no contradiction among them is not claimed to be monotone."""
    from fractions import Fraction
    byc = {c["cell"]: c for c in g["cells"]}

    def m(c):
        if not c or c["status"] not in (T.HOLDS, T.FAILS):
            return None
        v = (c.get("min_any") or {}).get("margin")
        try:
            return Fraction(str(v))
        except (ValueError, ZeroDivisionError, TypeError):
            return None
    out = []
    for axis, n_i, n_j, key in (("x", len(req["x_values"]), len(req["y_values"]), lambda a, b: f"{a}.{b}"), ("y", len(req["y_values"]), len(req["x_values"]), lambda a, b: f"{b}.{a}")):
        hit = None
        for j in range(n_j):
            for i in range(n_i - 1):
                c1, c2 = byc.get(key(i, j)), byc.get(key(i + 1, j)); m1, m2 = m(c1), m(c2)
                if m1 is not None and m2 is not None and m2 > m1:
                    hit = {"axis": req[axis], "v1": req[axis + "_values"][i], "v2": req[axis + "_values"][i + 1], "m1": (c1.get("min_any") or {}).get("margin"), "m2": (c2.get("min_any") or {}).get("margin")}
                    break
            if hit:
                break
        if hit:
            out.append(hit)
    return out


def section(desk, tid, rec_t, spec, case, q, lang, csrf=None, href_base="/thesis", keep=None) -> str:
    try:
        req, srec = current(desk, tid, spec, case, q)
    except DeltaRefusal as exc:
        return f'<section aria-labelledby="h-ts"><h2 id="h-ts">{K.esc(x("h", lang))}</h2>{K.refusal_html(exc, lang)}</section>'
    if req is None:
        return ""
    return render(spec, case, req, srec, q, lang, csrf=csrf, href_base=href_base, keep=keep or {"company": spec["entity"], "tid": tid, "v": str(rec_t["version"])})


def _neg(v):
    """−v as a string: exact for a spec/3 value ('p/q' or a long decimal), the recorded Decimal form otherwise."""
    from v9.delta import workspace as w
    return w.xs(-w.q(v)) if w.is_rational_str(v) or w.full_active() else str(-D(v))


def render(spec, case, req, srec, q, lang, *, csrf=None, href_base="/thesis", keep=None, unit=None) -> str:
    from v9.delta import thesis as T, thesis_view as TV
    with TV.exact_display(T.spec_full(spec)):                                   # R03-33: a spec/3 stress page shows exact values
        return _render(spec, case, req, srec, q, lang, csrf=csrf, href_base=href_base, keep=keep, unit=unit)


def _render(spec, case, req, srec, q, lang, *, csrf=None, href_base="/thesis", keep=None, unit=None) -> str:
    e = K.esc; keep = dict(keep or {}); unit = unit or spec["unit"]
    g = S.grid(spec, case, req)
    axes = {a["name"]: a for a in spec["domain"]["axes"]}
    sel = _g(q, "gc") or next((m["cell"] for m in g["minimal_failures"]), None) or "0.0"
    sk = dict(keep, gx=req["x"], gy=req["y"], **{"gf_" + k: v for k, v in req["fixed"].items()}, **({"gs": srec["stress_id"]} if srec else {}))
    o = [f'<section aria-labelledby="h-ts" id="ts"><h2 id="h-ts">{e(x("h", lang))}</h2>']
    c_ = g["counts"]
    o.append(f'<p>{e(x("lead", lang).format(h=c_["HOLDS"], n=g["evaluated"], f=c_["FAILS"]))} <span class="mut">{e(x("counts", lang))}</span></p>')
    if not g["complete"]:
        o.append(f'<p class="banner">{e(x("lead_partial", lang).format(e=g["evaluated"], t=g["total"], why=g["stopped"]))}</p>')
    mins = {m["cell"]: m for m in g["minimal_failures"]}
    if mins:
        o.append(f'<p>{e(x("minimal", lang))}{_frtypo.colon(lang)} ' + "; ".join(
            e(", ".join(f'{tr(axes[k]["label"], lang)} {_n(v, lang)}' for k, v in m["point"].items() if k in (req["x"], req["y"]))) + (f' <span class="tag">{e(x("uncertain", lang))}</span>' if not m["certain"] else "")
            for m in g["minimal_failures"]) + "</p>")
        bad = order_check(g, req)
        for b_ in bad:                                                       # R03-44 yd YD-STRESS-DIR-01
            o.append(f'<p class="flash" role="status" data-axis-order="CONTRADICTED" data-axis="{e(b_["axis"])}">' + e(x("order_bad", lang).format(axis=tr(axes[b_["axis"]]["label"], lang), v1=_n(b_["v1"], lang), m1=_n(b_["m1"], lang), v2=_n(b_["v2"], lang), m2=_n(b_["m2"], lang))) + "</p>")
        if "0.0" in mins:
            p0 = mins["0.0"]["point"]; is_base = all(_same(v, _base_value(spec, axes[k])) for k, v in p0.items() if k in axes)
            if is_base and not bad:
                o.append(f'<p class="mut" data-first-point="BASE">{e(x("base_fails", lang))}</p>')
            else:
                try:
                    st0 = T.evaluate(spec, case, T.engine_assumptions(spec))["status"]
                except DeltaRefusal:
                    st0 = None
                bs = x("base_holds", lang) if st0 == T.HOLDS else (x("base_fails_word", lang) if st0 == T.FAILS else x("base_unknown", lang))
                o.append(f'<p class="mut" data-first-point="NOT_BASE" data-base-status="{e(st0 or "")}">' + e(x("first_fails", lang).format(point=", ".join(f'{tr(axes[k]["label"], lang)} {_n(v, lang)}' for k, v in p0.items() if k in axes), base_state=bs)) + "</p>")
    fx = [f'{tr(axes[k]["label"], lang)} = {_n(v, lang)}' for k, v in req["fixed"].items()]
    # grid table: rows = y values, columns = x values; each cell a link
    head = ["↓ y · x →"] + [_n(v, lang) for v in req["x_values"]]
    rows = []
    byc = {c["cell"]: c for c in g["cells"]}
    for j, yv in enumerate(req["y_values"]):
        r = [e(_n(yv, lang))]
        for i, _ in enumerate(req["x_values"]):
            c = byc[f"{i}.{j}"]; st_ = x(c["status"], lang) if c["status"] in X["en"] else c["status"]
            if c["status"] in (T.HOLDS, T.FAILS):
                ff = c.get("first_failure"); te = c.get("terminal") or {}
                main = f'{st_}{_frtypo.colon(lang)} {_n(ff["margin"], lang)} ({ff["id"]})' if ff else f'{st_}{_frtypo.colon(lang)} {_n((c.get("min_any") or {}).get("margin"), lang)}'   # R03-52 xj
                sub = f'{x("end", lang)} {te.get("id")}\u00a0: {_n(te.get("margin"), lang)}' if lang == "fr" else f'{x("end", lang)} {te.get("id")}: {_n(te.get("margin"), lang)}'
            else:
                main, sub = st_, ""
            star = " ★" if c["cell"] in mins else ""
            cur = ' aria-current="true"' if c["cell"] == sel else ""
            lab = ", ".join(f'{tr(axes[k]["label"], lang)} {_n(v, lang)}' for k, v in c["point"].items() if k in (req["x"], req["y"])) + f" — {main}"
            cls = ' class="chg"' if c["status"] == T.FAILS else ""
            r.append(f'<a href="{e(K.href(href_base, lang, dict(sk, gc=c["cell"])))}#ts"{cur} aria-label="{e(lab)}"><span{cls}>{e(main)}{star}</span></a><br><span class="mut">{e(sub)}</span>')
        rows.append(r)
    o.append(f'<p class="mut">{e(x("y", lang))} (y){_frtypo.colon(lang)} {e(tr(axes[req["y"]]["label"], lang))} · {e(x("x", lang))} (x){_frtypo.colon(lang)} {e(tr(axes[req["x"]]["label"], lang))}</p>')
    o.append(K.table(f'{x("margin_u", lang)} ({unit}) — {x("fixed", lang)}{_frtypo.colon(lang)} {_frtypo.sep(lang).join(fx) or "—"}', head, rows, numeric_from=1))
    for k, v in req["fixed"].items():                                        # R03-44 yd: a held value that is not the thesis base is stated
        b_ = _base_value(spec, axes[k]) if k in axes else None
        if b_ is not None and not _same(v, b_):
            o.append(f'<p class="mut" data-held-not-base="{e(k)}">' + e(x("held_not_base", lang).format(axis=tr(axes[k]["label"], lang), v=_n(v, lang), b=_n(b_, lang))) + "</p>")
    # selected cell
    c = byc.get(sel)
    if c and c["status"] in (T.HOLDS, T.FAILS):
        wit = S.witness(spec, case, g, sel); sm = wit["summary"]; rp = S.replay(spec, case, wit)
        o.append(f'<h3>{e(x("cell", lang))}{_frtypo.colon(lang)} ' + e(", ".join(f'{tr(axes[k]["label"], lang)} {_n(v, lang)}' for k, v in c["point"].items() if k in (req["x"], req["y"]))) + "</h3>")
        ff, mp, te = sm["first_failure"], sm["min_payment_checkpoint"], sm["terminal"]
        lbl = lambda t: (tr(t.get("label"), lang) + f' ({t["id"]})') if t.get("label") else t["id"]
        items = [f'<li><strong>{e(x("first", lang))}</strong>{_frtypo.colon(lang)} ' + (e(f'{lbl(ff)} — {_n(ff["margin"], lang)} {unit}') if ff else e(x("none_fail", lang))) + "</li>",
                 f'<li><strong>{e(x("minpay", lang))}</strong>{_frtypo.colon(lang)} ' + (e(f'{lbl(mp)} — {_n(mp["margin"], lang)} {unit}') if mp else e(x("no_pay", lang))) + "</li>",
                 f'<li><strong>{e(x("terminal", lang))}</strong>{_frtypo.colon(lang)} ' + e(f'{te["id"]} — {_n(te["margin"], lang)} {unit}' if te else "—") + "</li>"]
        o.append('<ul class="c">' + "".join(items) + "</ul>")
        o.append(before_after_html(spec, case, req, g, c, lang, unit, axes))  # R03-45 ze (order §18)
        for t_ in sm["timeline"]:
            if t_["kind"] == "PAYMENT_CHECKPOINT" and t_.get("tested_alternatives"):
                o.append(K.table(f'{x("alts", lang)}{_frtypo.colon(lang)} {lbl(t_)}', [x("alloc", lang), x("minm", lang), x("status", lang)],
                                 [[e(f'{tr(a_["profile"], lang)}' + (" · undated principal before" if lang != "fr" and a_["undated_before"] else (" · principal non daté avant" if a_["undated_before"] else ""))), e(_n(a_["margin"], lang)), e(x("HOLDS" if a_["holds"] else "FAILS", lang))] for a_ in t_["tested_alternatives"]]))
        if sm.get("dated_payments_in_failing_period"):
            o.append(f'<p>{e(x("dated", lang))}{_frtypo.colon(lang)} ' + "; ".join(e(f'{d_["label"]} {d_["date"]}: {_n(d_["amount"], lang)}') for d_ in sm["dated_payments_in_failing_period"]) + "</p>")
        o.append(f'<p class="mut">{e(x("replay", lang))}{_frtypo.colon(lang)} {e(x(rp["status"], lang))}</p>')
        if req.get("levers"):
            rv = S.recovery(spec, case, wit["assumptions"], req["levers"])
            o.append(recovery_table(rv, lang, unit, axes_labels=None))
            o.append(combinations_table(S.recovery_sets(spec, case, wit["assumptions"], req["levers"]), lang, unit))
        else:
            o.append(f'<p class="mut">{e(x("no_levers", lang))}</p>')
    # axis chooser + downloads + save
    opts = lambda cur: "".join(f'<option value="{K.esc_exact(n)}"{" selected" if n == cur else ""}>{e(tr(a["label"], lang))}</option>' for n, a in axes.items())
    hid = "".join(f'<input type="hidden" name="{e(k)}" value="{K.esc_exact(v)}">' for k, v in dict(keep, lang=lang).items())
    held_sel = "".join(f'<label>{e(tr(a["label"], lang))}<br><select name="gf_{K.esc_exact(n)}">' + "".join(f'<option value="{K.esc_exact(str(v))}"{" selected" if str(v) == req["fixed"].get(n) else ""}>{e(_n(v, lang))}'
                                                                                                         + (f' ({e(x("base", lang).lower())})' if _same(v, _base_value(spec, a)) else "") + "</option>" for v in a["values"]) + "</select></label>"
                       for n, a in axes.items() if n in req["fixed"])
    o.append(f'<form method="get" action="{e(href_base)}#ts" class="noprint"><fieldset><legend>{e(x("choose", lang))}</legend>{hid}<div class="grid">'
             f'<label>{e(x("x", lang))}<br><select name="gx">{opts(req["x"])}</select></label><label>{e(x("y", lang))}<br><select name="gy">{opts(req["y"])}</select></label></div>'
             + (f'<p class="mut">{e(x("held_h", lang))}</p><div class="grid" data-held-selectors="{len(req["fixed"])}">{held_sel}</div>' if held_sel else "") +
             f'<p><button type="submit">{e(x("show", lang))}</button></p></fieldset></form>')
    if href_base == "/thesis":
        o.append(f'<p class="noprint"><a href="{e(K.href("/thesis/export", lang, dict(sk, kind="stress", gc=sel)))}">{e(x("dl", lang))}</a></p>')
        if csrf and srec is None:
            o.append(f'<form method="post" action="/thesis/stress/save?lang={e(lang)}" class="noprint"><input type="hidden" name="csrf" value="{K.esc_exact(csrf)}">' +
                     "".join(f'<input type="hidden" name="{e(k)}" value="{K.esc_exact(v)}">' for k, v in dict(keep, gx=req["x"], gy=req["y"], **{"gf_" + k_: v_ for k_, v_ in req["fixed"].items()}).items()) + f'<button class="sec" type="submit">{e(x("save", lang))}</button></form>')
        elif srec:
            o.append(f'<p class="mut">{e(x("saved", lang))}{_frtypo.colon(lang)} {e(srec["stress_id"])} · {e(srec["saved_at"])}</p>')
    o.append("</section>")
    return "".join(o)


BA_T = {"en": {"h": "From the base to this combination", "change": "{label} ({path}): base {b} → tested {v} (change {d})", "no_change": "No input differs from the base.",
               "before": "Result before (thesis base)", "after": "Result after (this combination)", "res": "{st}; lowest margin {m} at {at}", "first": "; first failure at {ff}",
               "delta": "Amount of change in the lowest margin", "constraint": "Financial constraint tested", "domain": "Tested domain",
               "domain_v": "{x}: {xv}; {y}: {yv}; held: {held}", "limits": "Search limitation",
               "limits_v": "A bounded search over the listed values only: nothing is claimed between or beyond them, and a holding cell is not a proof that other values hold.",
               "repro": "Displayed failure witnesses re-run on the engine with their own inputs", "repro_v": "{k} of {n} reproduce", "holds": "holds", "fails": "fails"},
        "fr": {"h": "Du scénario de base à cette combinaison", "change": "{label} ({path})\u00a0: base {b} → testé {v} (écart {d})", "no_change": "Aucune donnée ne diffère du scénario de base.",
               "before": "Résultat avant (base de la thèse)", "after": "Résultat après (cette combinaison)", "res": "{st}\u00a0; marge minimale {m} à {at}", "first": "\u00a0; premier échec à {ff}",
               "delta": "Écart de la marge minimale", "constraint": "Contrainte financière testée", "domain": "Domaine testé",
               "domain_v": "{x}\u00a0: {xv}\u00a0; {y}\u00a0: {yv}\u00a0; fixés\u00a0: {held}", "limits": "Limite de la recherche",
               "limits_v": "Recherche bornée aux seules valeurs listées\u00a0: rien n’est affirmé entre elles ni au-delà, et une cellule qui tient ne prouve pas que d’autres valeurs tiennent.",
               "repro": "Témoins d’échec affichés recalculés par le moteur avec leurs propres données", "repro_v": "{k} sur {n} reproduits", "holds": "tient", "fails": "échoue"}}


def _path_words(path, L) -> str:
    """R03-49 lead (R0349-LEAD-VISIBLE-KEYS-03): the changed input is named by the axis label; its engine path (operating_cash.P1) is
    shown as the period it applies to, never as the stored key."""
    per = str(path).rsplit(".", 1)[-1] if "." in str(path) else ""
    return (("période " if L == "fr" else "period ") + per) if per else ("donnée modifiée" if L == "fr" else "changed input")


def before_after_html(spec, case, req, g, c, lang, unit, axes) -> str:
    """R03-45 ze (order §18): starting and changed assumptions, result before and after, amount of change, first failure, the constraint,
    the tested domain and the search limits for the selected combination, plus the re-run of every displayed failure witness (derived)."""
    e = K.esc; L = "fr" if lang == "fr" else "en"; t_ = BA_T[L]; ba = S.before_after(spec, case, c["point"]); vd = S.verify_displayed(spec, case, g, [c["cell"]])
    lab = lambda k: tr(axes[k]["label"], lang) if k in axes else k          # noqa: E731
    st = lambda r_: t_["holds"] if r_["status"] == T.HOLDS else (t_["fails"] if r_["status"] == T.FAILS else r_["status"])  # noqa: E731
    res = lambda r_: t_["res"].format(st=st(r_), m=_n(r_["lowest_margin"], lang), at=r_["lowest_at"] or "—") + (t_["first"].format(ff=r_["first_failure"]["id"]) if r_.get("first_failure") else "")  # noqa: E731
    chg = [t_["change"].format(label=lab(x_["axis"]), path=_path_words(x_["path"], L), b=_n(x_["base"] or "0", lang), v=_n(x_["value"], lang), d=_n(x_["change"], lang)) for x_ in ba["changes"]] or [t_["no_change"]]
    held = ", ".join(f'{lab(k)} = {_n(v, lang)}' for k, v in req["fixed"].items()) or "—"
    rows = [(t_["before"], res(ba["before"]), "BEFORE"), (t_["after"], res(ba["after"]), "AFTER"), (t_["delta"], f'{_n(ba["margin_change"], lang)} {unit}', "MARGIN_CHANGE"),
            (t_["constraint"], _frtypo.fr(ba["constraint"]["formula"][L]) if L == "fr" else ba["constraint"]["formula"][L], "CONSTRAINT"),   # R03-52 xj: as on the thesis page
            (t_["domain"], t_["domain_v"].format(x=lab(req["x"]), xv=", ".join(_n(v, lang) for v in req["x_values"]), y=lab(req["y"]), yv=", ".join(_n(v, lang) for v in req["y_values"]), held=held), "DOMAIN"),
            (t_["limits"], t_["limits_v"], "LIMITS"), (t_["repro"], t_["repro_v"].format(k=vd["reproduced"], n=vd["checked"]), "WITNESSES_REPRODUCED")]
    return (f'<section data-before-after="{e(c["cell"])}" data-witnesses-reproduced="{vd["reproduced"]}/{vd["checked"]}"><h4>{e(t_["h"])}</h4><ul class="c">' + "".join(f'<li data-changed-input="1">{e(x_)}</li>' for x_ in chg)
            + "</ul><dl>" + "".join(f'<dt data-ba="{k}">{e(h)}</dt><dd>{e(v)}</dd>' for h, v, k in rows) + "</dl></section>")


def recovery_table(rv, lang, unit, axes_labels=None) -> str:
    e = K.esc
    rows = []
    for r in rv["rows"]:
        fv = lambda v: "—" if v is None else (json.dumps(v, ensure_ascii=False) if isinstance(v, (list, dict, bool)) else str(v))
        ch = _frtypo.sep(lang).join(f'{c["path"]}{_frtypo.colon(lang)} {fv(c["before"])} → {fv(c["after"])}' for c in r.get("changed_inputs", [])) or "—"   # R03-52 xj
        if lang == "fr":
            ch = ch.replace(" on 20", " le 20")
        why_ = [why(s_, lang) for s_ in (r.get("infeasibility") or [])]
        for a in r.get("assumed_prerequisites") or []:
            why_.append(f'{x("assumed", lang)} {a.get("condition") or ""} {a["prerequisite"]} ({x("observed", lang)}{_frtypo.colon(lang)} {a["observed"]})')
        b = r.get("binding") or {}
        from v9.delta import thesis_view as TV
        why_.append(f'{TV.x(b["origin"], lang) if b.get("origin") in TV.X["en"] else b.get("origin")}{_frtypo.colon(lang)} {tr(b.get("note") or b.get("ref"), lang)}')
        dd = r.get("earliest_deficit")
        dd_s = (dd.get("id") or dd.get("date")) if dd else "—"
        rows.append([e(tr(r["label"], lang)), e(x(r["kind"], lang) if r["kind"] in X["en"] else str(r["kind"])), e(ch),          # R03-42 we: an unknown kind is shown, never a KeyError e(x(r["status"], lang) if r["status"] in X["en"] else r["status"]), e(dd_s),
                     e(_n(r.get("min_margin"), lang)), e(_n(r.get("terminal_margin"), lang)), e(" · ".join(why_))])
    nd = [tr(next(r["label"] for r in rv["rows"] if r["id"] == i), lang) for i in rv["pareto"]["non_dominated"]]
    return (f'<h3>{e(x("rec", lang))}</h3>' + K.table(f'{x("rec", lang)} ({unit})', [x("lever", lang), x("kind", lang), x("changed", lang), x("result", lang), x("deficit", lang), x("minm", lang), x("termm", lang), x("why", lang)], rows, numeric_from=5) +
            f'<p>{e(x("pareto", lang))}{_frtypo.colon(lang)} {e(", ".join(nd) or "—")}</p><p class="mut">{e(x("rec_note", lang))}</p>' +
            ("" if not rv.get("not_evaluated") else f'<p class="flash" role="status" data-recovery="INCOMPLETE">{e(CX_T["single_inc"]["fr" if lang == "fr" else "en"])}</p><ul>' +
             "".join(f'<li data-not-evaluated="{e(lv.get("id") or "")}">{e(CX_T["noteval"]["fr" if lang == "fr" else "en"])}{_frtypo.colon(lang)} {e(tr(lv.get("label"), lang))} — {e(gen(lv["reason"], lang))}</li>' for lv in rv["not_evaluated"]) + "</ul>"))      # R0339-WB-LEVER-CAP


def export_bytes(desk, tid, rec_t, spec, case, q) -> bytes:
    req, srec = current(desk, tid, spec, case, q)
    if req is None:
        raise DeltaRefusal("STRESS", "this thesis has fewer than two domain axes")
    g = S.grid(spec, case, req)
    blob = S.export(spec, case, req, g, _g(q, "gc") or None, srec)
    return json.dumps(blob, indent=1, ensure_ascii=False, default=str).encode("utf-8")


def save(desk, form) -> dict:
    from v9.delta import thesis_view as TV
    tkr = (form.get("company") or "").upper(); tid = form.get("tid", "")
    if tid not in TV.theses_for(desk, tkr):
        raise DeltaRefusal("DESK", "no such thesis for this company")
    st = TV.store_for(desk); rec = st.get(tid, int(form["v"]) if str(form.get("v", "")).isdecimal() else None)
    spec = rec["spec"]; case = st.case(spec["case"]["digest"])
    q = {k: [form.get(k, "")] for k in ("gx", "gy")} | {k: [v] for k, v in form.items() if k.startswith("gf_")}       # R03-44 yd: held values too
    req, srec = current(desk, tid, spec, case, q)
    return srec or store_for(desk).save(req, note="customer saved the stress selection")


# ---------------------------------------------------------------- fictional reference page

def v_fixture(desk, lang, q) -> bytes:
    e = K.esc
    o = [f'<p class="banner">{e(x("fx_banner", lang))}</p>', f'<h2>{e(x("fx_grid", lang))}</h2>']
    c = F.fixture_case(); s = F.grid_spec(c)
    req = S.request(s, c, x="x_operating_cash_change", y="y_ineligible_overrun", thesis_id="FICT-GRID")
    body = render(s, c, req, None, q, lang, href_base="/stress", keep={})
    o.append(body.replace(f'<h2 id="h-ts">{e(x("h", lang))}</h2>', "", 1))
    lg = F.timing_ledger(); res = S.ledger(lg); rv = S.ledger_recovery(lg, F.timing_levers())
    o.append(f'<section aria-labelledby="h-fx2"><h2 id="h-fx2">{e(x("fx_timing", lang))}</h2><p class="mut">{e(x("fx_order", lang))}</p>')
    o.append(K.table(f'{x("fx_timing", lang)} (USD millions)', [x("date", lang), x("receipts", lang), x("payments", lang), x("at_pay", lang), x("res_after", lang), x("status", lang)],
                     [[e(r["date"]), e(_n(r["receipts"], lang)), e(_n(r["payments"], lang)), e(_n(r["at_payment"], lang)), e(_n(r["resources_after"], lang)),
                       e(x("HOLDS" if r["holds"] else "FAILS", lang) if r["holds"] is not None else "—")] for r in res["rows"]]))
    fd = res["first_deficit"]
    o.append(f'<ul class="c"><li><strong>{e(x("first", lang))}</strong>{_frtypo.colon(lang)} {e(fd["date"] + " — " + _n(fd["resources"], lang) if fd else x("none_fail", lang))}</li>'
             f'<li><strong>{e(x("minpay", lang))}</strong>{_frtypo.colon(lang)} {e(res["min_at_payment"]["date"])} — {e(_n(res["min_at_payment"]["resources"], lang))}</li>'
             f'<li><strong>{e(x("terminal", lang))}</strong>{_frtypo.colon(lang)} {e(res["terminal"]["date"])} — {e(_n(res["terminal"]["resources"], lang))}</li></ul><p class="mut">{e(x("neg", lang))}</p>')
    o.append(recovery_table(rv, lang, "USD millions"))
    o.append("</section>")
    lg2 = F.r0310_timing_ledger(); r2 = S.ledger(lg2)
    o.append(f'<section aria-labelledby="h-fx3"><h2 id="h-fx3">{e(CX_T["fx3"]["fr" if lang == "fr" else "en"])}</h2><p>{e(CX_T["fx3_lead"]["fr" if lang == "fr" else "en"])}</p>'
             f'<p><strong>{e(x("first", lang))}</strong>{_frtypo.colon(lang)} {e(r2["first_deficit"]["date"])} — {e(CX_T["short"]["fr" if lang == "fr" else "en"])} {e(_n(r2["first_deficit"]["shortfall"], lang))} · <strong>{e(x("terminal", lang))}</strong>{_frtypo.colon(lang)} {e(_n(r2["terminal"]["margin"], lang))}</p>')
    o.append(combinations_table(S.ledger_recovery_sets(lg2, F.r0310_timing_levers()), lang, "FICT units") + "</section>")
    o.append(_exact_ledger_section(lang))                                        # R03-34 W02: the exact successor contract on a one-cent ledger
    return K.shell(lang, x("fx_title", lang), "thesis", "".join(o), {}, None)


EX_T = {"h": {"en": "Exact dated ledger (dated-ledger/2): a one-cent case", "fr": "Registre daté exact (dated-ledger/2) : un cas à un cent"},
        "lead": {"en": "FICTIONAL, USD millions. Opening 10 on 1 January 2027; payment 9.99999999 on 2 January; payment 0.00000002 on 1 February; receipt 0.00000003 on 3 February; same-day order stated: receipts before payments. A receipt after a payment date never cures that payment.",
                 "fr": "FICTIF, millions de USD. Ouverture 10 le 1er janvier 2027 ; paiement 9,99999999 le 2 janvier ; paiement 0,00000002 le 1er février ; encaissement 0,00000003 le 3 février ; ordre du même jour indiqué : encaissements avant paiements. Un encaissement postérieur à une date de paiement ne couvre jamais ce paiement."},
        "contract": {"en": "Calculation: exact (dated-ledger/2, yuclaw.calc-precision/exact-1): balances, shortfalls and margins are calculated and recorded without rounding.",
                     "fr": "Calcul : exact (dated-ledger/2, yuclaw.calc-precision/exact-1) : soldes, manques et marges sont calculés et enregistrés sans arrondi."},
        "mig": {"en": "The same ledger saved under the recorded rules (dated-ledger/1) gives, as recorded:", "fr": "Le même registre selon les règles enregistrées (dated-ledger/1) donne, tel qu’enregistré :"},
        "mig_note": {"en": "Moving a ledger to the exact contract is an explicit preview; the recorded ledger and its result are not changed.", "fr": "Passer un registre au contrat exact est un aperçu explicite ; le registre enregistré et son résultat ne changent pas."}}


def exact_cent_ledger(schema=None) -> dict:
    """FICTIONAL one-cent dated ledger (USD millions) shown on /stress under the exact contract."""
    ev = [{"id": "P1", "kind": "payment", "date": "2027-01-02", "amount": "9.99999999", "label": "payment (fictional)", "origin": "ASSUMPTION", "contractual": True},
          {"id": "P2", "kind": "payment", "date": "2027-02-01", "amount": "0.00000002", "label": "payment (fictional)", "origin": "ASSUMPTION", "contractual": True},
          {"id": "R1", "kind": "receipt", "date": "2027-02-03", "amount": "0.00000003", "label": "receipt (fictional)", "origin": "ASSUMPTION"}]
    return {"schema": schema or S.LEDGER_SCHEMA_EXACT, "label": "FICTIONAL exact one-cent ledger", "entity": "FICT-CENT", "unit": "USD millions", "financing_policy": "NO_NEW_FINANCING_INFLOWS",
            "same_day_order": "RECEIPTS_BEFORE_PAYMENTS", "floor": "0", "opening": {"value": "10", "date": "2027-01-01", "basis": "fictional"}, "events": ev}


def _exact_ledger_section(lang) -> str:
    e = K.esc; L = "fr" if lang == "fr" else "en"; res = S.ledger(exact_cent_ledger()); mig = S.migrate_ledger(exact_cent_ledger(S.LEDGER_SCHEMA))
    from v9.delta import thesis_view as TV
    with TV.exact_display(True):
        rows = [[e(r["date"]), e(_n(r["receipts"], lang)), e(_n(r["payments"], lang)), e(_n(r["at_payment"], lang)), e(_n(r["resources_after"], lang)),
                 e(x("HOLDS" if r["holds"] else "FAILS", lang) if r["holds"] is not None else "—")] for r in res["rows"]]
        fd = res["first_deficit"]
        o = [f'<section aria-labelledby="h-fx4" data-ledger-contract="{e(res["schema"])}" data-precision="{e(res.get("precision") or "")}"><h2 id="h-fx4">{e(EX_T["h"][L])}</h2><p>{e(EX_T["lead"][L])}</p><p class="mut">{e(EX_T["contract"][L])}</p>',
             K.table(f'{EX_T["h"][L]} (USD millions)', [x("date", lang), x("receipts", lang), x("payments", lang), x("at_pay", lang), x("res_after", lang), x("status", lang)], rows),
             f'<p data-ledger-first="{e(fd["date"] if fd else "")}:{e(fd["shortfall"] if fd else "")}" data-ledger-terminal="{e(res["terminal"]["resources"])}"><strong>{e(x("first", lang))}</strong>{_frtypo.colon(lang)} '
             f'{e(fd["date"] + " — " + CX_T["short"][L] + " " + _n(fd["shortfall"], lang) if fd else x("none_fail", lang))} · <strong>{e(x("terminal", lang))}</strong>{_frtypo.colon(lang)} {e(_n(res["terminal"]["resources"], lang))}</p>']
        b = mig["before"]
        o.append(f'<p class="mut" data-ledger-recorded="{e(b["status"])}:{e((b["first_deficit"] or {}).get("shortfall") or "")}">{e(EX_T["mig"][L])} {e(x(b["status"], lang))}'
                 f'{e(" — " + CX_T["short"][L] + " " + _n(b["first_deficit"]["shortfall"], lang) if b["first_deficit"] else "")}. {e(EX_T["mig_note"][L])}</p></section>')
    return "".join(o)


CX_T = {"title": {"en": "Combinations of the listed levers", "fr": "Combinaisons des leviers listés"}, "levers": {"en": "Levers", "fr": "Leviers"}, "res": {"en": "Result", "fr": "Résultat"},
        "first": {"en": "First failed payment", "fr": "Premier paiement non couvert"}, "low": {"en": "Lowest at a payment", "fr": "Plus bas à un paiement"}, "end": {"en": "Period end", "fr": "Fin de période"},
        "cond": {"en": "Conditional on", "fr": "Conditionnel à"}, "none": {"en": "none (base)", "fr": "aucun (base)"}, "minimal": {"en": "Minimal sets that remove the gap (no lever in them can be dropped; within this list only)", "fr": "Ensembles minimaux qui suppriment le manque (aucun levier ne peut en être retiré ; dans cette liste seulement)"},
        "minimal_inc": {"en": "Minimal sets among the tested combinations only (a set using a lever not evaluated may be smaller)", "fr": "Ensembles minimaux parmi les combinaisons testées seulement (un ensemble utilisant un levier non évalué peut être plus petit)"},
        "single_inc": {"en": "Incomplete: some listed levers were not compared (limit reached).", "fr": "Incomplet : certains leviers listés n’ont pas été comparés (limite atteinte)."},
        "late": {"en": "arrives too late for the first failed payment", "fr": "arrive trop tard pour le premier paiement non couvert"}, "sep": {"en": "Separate policy scenario (not combined)", "fr": "Scénario de politique distinct (non combiné)"},
        "refused": {"en": "Not usable here", "fr": "Non utilisable ici"}, "noteval": {"en": "Not evaluated", "fr": "Non évalué"},
        "incomplete": {"en": "Incomplete: some listed levers were not combined, so a smaller set than those shown may exist.", "fr": "Incomplet : certains leviers listés n’ont pas été combinés ; un plus petit ensemble que ceux affichés peut donc exister."}, "short": {"en": "short by", "fr": "manque de"}, "domain": {"en": "Domain", "fr": "Domaine"},
        "fx3": {"en": "Fictional timing fixture: timely, late, prohibited and conditional help", "fr": "Cas fictif de calendrier : aide à temps, tardive, interdite et conditionnelle"},
        "fx3_lead": {"en": "Opening 60; operating cash 30 on 30 June; obligation 100 on 1 July; operating cash 60 on 31 December; floor 0 (FICT units). The July payment is short by 10 although the year ends +50: the shortfall is an unmet obligation, not a reported negative bank balance.",
                     "fr": "Ouverture 60 ; trésorerie d'exploitation 30 le 30 juin ; obligation 100 le 1er juillet ; trésorerie d'exploitation 60 le 31 décembre ; plancher 0 (unités FICT). Le paiement de juillet manque de 10 bien que l'année finisse à +50 : le manque est une obligation non couverte, pas un solde bancaire négatif publié."}}


def combinations_table(rv, lang, unit) -> str:
    e = K.esc; L = "fr" if lang == "fr" else "en"; lab = {lv["id"]: tr(lv["label"], lang) for lv in rv["levers"]}
    pt = lambda t, k_m="margin": "—" if not t else f'{t.get("id") or t.get("date")}: {_n(t.get(k_m) if t.get(k_m) is not None else t.get("resources"), lang)}'
    rows = []
    for r_ in rv["results"]:
        first = r_.get("first_failure") or r_.get("first_deficit")
        fs = "—" if not first else f'{first.get("id") or first.get("date")} — {CX_T["short"][L]} {_n(first.get("shortfall") or _neg(first["margin"]), lang)}'
        rows.append([e(" + ".join(lab[i] for i in r_["levers"]) or CX_T["none"][L]), e(x(r_["status"], lang) if r_["status"] in X["en"] else r_["status"]) + (f'<br><span class="mut">{e(r_.get("reason", ""))}</span>' if r_.get("reason") else ""),
                     e(fs), e(pt(r_.get("min_payment_checkpoint") or r_.get("min_at_payment"))), e(pt(r_.get("terminal"))), e(", ".join(lab.get(c, c) for c in r_.get("conditional_on") or []) or "—")])
    o = [f'<h3>{e(CX_T["title"][L])}</h3><p class="mut">{e(CX_T["domain"][L])}{_frtypo.colon(lang)} {e(gen(rv["domain"], lang))}</p>']
    late = [t for t in rv["timing"] if t["too_late_for_first_failure"]]
    if late:
        o.append("<ul>" + "".join(f'<li>{e(lab[t["lever"]])} ({e(t["effective"])}): {e(CX_T["late"][L])}</li>' for t in late) + "</ul>")
    o.append(K.table(f'{CX_T["title"][L]} ({unit})', [CX_T["levers"][L], CX_T["res"][L], CX_T["first"][L], CX_T["low"][L], CX_T["end"][L], CX_T["cond"][L]], rows, numeric_from=9))
    o.append(f'<p data-minimality="{e(rv.get("minimality") or "")}"><strong>{e(CX_T["minimal_inc" if rv.get("not_evaluated") else "minimal"][L])}</strong>: ' + e(" | ".join(" + ".join(lab[i] for i in m["levers"]) for m in rv["minimal_successful_sets"]) or "—") + f' <span class="mut">({e(gen(rv["ranking"]["basis"], lang))})</span></p>')
    if rv["separate_policy"] or rv["refused"]:
        o.append("<ul class=\"mut\">" + "".join(f'<li>{e(CX_T["sep"][L])}{_frtypo.colon(lang)} {e(tr(lv["label"], lang))} — {e(reason_txt(lv["reason"], lang))}</li>' for lv in rv["separate_policy"]) +
                 "".join(f'<li>{e(CX_T["refused"][L])}{_frtypo.colon(lang)} {e(tr(lv.get("label"), lang))} — {e(reason_txt(lv["reason"], lang))}</li>' for lv in rv["refused"]) + "</ul>")
    if rv.get("not_evaluated"):                                              # R0338-COMBO-01: never dropped silently
        o.append(f'<p class="flash" role="status" data-combinations="INCOMPLETE">{e(CX_T["incomplete"][L])}</p><ul>' + "".join(f'<li data-not-evaluated="{e(lv["id"])}">{e(CX_T["noteval"][L])}{_frtypo.colon(lang)} {e(tr(lv.get("label"), lang))} — {e(gen(lv["reason"], lang))}</li>' for lv in rv["not_evaluated"]) + "</ul>")
    o.append(answer_kinds_html(rv, lang, lab))                                # R03-45 ze (order §19)
    o.append("<ul class=\"mut\">" + "".join(f"<li>{e(gen(l_, lang))}</li>" for l_ in rv["limits"]) + "</ul>")
    return "".join(o)


# R03-45 ze (order §19): six kinds of recovery answer, each named on its own (derived when the page is read; nothing saved)
AK_T = {"en": {"h": "What kind of answer each set is", "fewest": "Fewest changes among the tested sets", "fewest_v": "{k} change(s): {sets}",
               "incl": "Inclusion-minimal recoveries (no smaller part of the set works)", "cost": "Lowest tested declared cost", "cost_v": "{amt}: {sets}",
               "cost_none": "not compared: the levers have no comparable declared cost", "best": "Best tested improvement (highest lowest margin at a payment date)",
               "best_v": "{sets}: lowest margin {m} (base {b}; change {d}); {h}", "best_holds": "this set restores the condition", "best_fails": "this set does not restore the condition",
               "scope": "Scope of the search", "exh": "Exhaustive within the stated domain ({dom}): all {n} combinations were evaluated. This is not a global optimum: other actions, amounts or dates were not tested.",
               "inc": "Search incomplete: {n} combinations evaluated ({dom}); not evaluated: {ne}. A set with fewer changes, a lower cost or a better result that uses them is not excluded.",
               "none": "none of the tested sets", "na": "—"},
        "fr": {"h": "Nature de chaque réponse", "fewest": "Moins de changements parmi les ensembles testés", "fewest_v": "{k} changement(s)\u00a0: {sets}",
               "incl": "Rétablissements minimaux par inclusion (aucune partie plus petite de l’ensemble ne suffit)", "cost": "Plus faible coût déclaré testé", "cost_v": "{amt}\u00a0: {sets}",
               "cost_none": "non comparé\u00a0: les leviers n’ont pas de coût déclaré comparable", "best": "Meilleure amélioration testée (marge minimale la plus élevée à une date de paiement)",
               "best_v": "{sets}\u00a0: marge minimale {m} (base {b}\u00a0; écart {d})\u00a0; {h}", "best_holds": "cet ensemble rétablit la condition", "best_fails": "cet ensemble ne rétablit pas la condition",
               "scope": "Portée de la recherche", "exh": "Exhaustive dans le domaine indiqué ({dom})\u00a0: les {n} combinaisons ont toutes été évaluées. Ce n’est pas un optimum global\u00a0: d’autres actions, montants ou dates n’ont pas été testés.",
               "inc": "Recherche incomplète\u00a0: {n} combinaisons évaluées ({dom})\u00a0; non évalués\u00a0: {ne}. Un ensemble comptant moins de changements, moins coûteux ou meilleur qui les utilise n’est pas exclu.",
               "none": "aucun des ensembles testés", "na": "—"}}


def answer_kinds_html(rv, lang, lab) -> str:
    e = K.esc; L = "fr" if lang == "fr" else "en"; t_ = AK_T[L]; ak = S.answer_kinds(rv)
    nm = lambda m: " + ".join(lab.get(i, i) for i in m)                       # noqa: E731
    js = lambda ms: " | ".join(nm(m) for m in ms) or t_["none"]              # noqa: E731
    fc = ak["fewest_changes"]; lc = ak["lowest_tested_cost"]; bi = ak["best_tested_improvement"]
    nel = {lv.get("id"): tr(lv.get("label"), lang) for lv in rv.get("not_evaluated") or []}
    rows = [("FEWEST_CHANGES", t_["fewest"], t_["fewest_v"].format(k=fc["size"], sets=js(fc["sets"])) if fc else t_["none"]),
            ("INCLUSION_MINIMAL", t_["incl"], js(ak["inclusion_minimal"])),
            ("LOWEST_TESTED_COST", t_["cost"], t_["cost_v"].format(amt=_n(lc["amount"], lang), sets=js(lc["sets"])) if lc else t_["cost_none"]),
            ("BEST_TESTED_IMPROVEMENT", t_["best"], t_["best_v"].format(sets=js(bi["sets"]), m=_n(bi["lowest_margin"], lang), b=_n(bi["base_lowest_margin"], lang), d=_n(bi["change"], lang),
                                                                         h=t_["best_holds" if bi["holds"] else "best_fails"]) if bi else t_["na"]),
            ("EXHAUSTIVE_WITHIN_DOMAIN" if ak["exhaustive"] else "SEARCH_INCOMPLETE", t_["scope"],
             t_["exh"].format(n=ak["evaluated"], dom=gen(ak["domain"], lang)) if ak["exhaustive"] else t_["inc"].format(n=ak["evaluated"], dom=gen(ak["domain"], lang), ne=", ".join(nel.get(i, i) for i in ak["not_evaluated"]) or "—"))]
    return (f'<section data-answer-kinds="{"EXHAUSTIVE_WITHIN_DOMAIN" if ak["exhaustive"] else "SEARCH_INCOMPLETE"}"><h4>{e(t_["h"])}</h4><dl>'
            + "".join(f'<dt data-answer-kind="{k}">{e(h)}</dt><dd>{e(v)}</dd>' for k, h, v in rows) + "</dl></section>")

# R03-43 xl: French typography (’ and U+00A0 before ; : ! ?) of this module's French display tables; keys, codes and stored records unchanged
from v9.delta import frtypo as _frtypo  # noqa: E402
_frtypo.fr_tables(X, EX_T, CX_T)
_frtypo.fr_values(WHY_FR)
