"""R03-48 wf round 2: read-only pages over a saved funding plan for three opt-in readings. Every page is GET, saves nothing and leaves the
plan, its result and its fingerprint unchanged:

  /project/funding/debt     stated debt terms as counterfactual readings (debtterms.py, yuclaw.debt-terms/1)
  /project/funding/search   bounded multi-variable search over listed options (msearch.py, yuclaw.fplan-search/1)
  /project/funding/undated  undated receipts read under stated upper bounds (undated.py, yuclaw.undated-bound-reading/1)

The inputs are typed into the page by the customer (nothing is inferred from an issuer name or generic language). A malformed input is a
typed refusal shown on the page in the page's language, with the form kept."""
from __future__ import annotations

import json

import re

from v9.delta import frtypo as _frtypo
from v9.delta import debtterms as DT, desk as K, fplan as F, msearch as MS, project_view as V, research as R, undated as UD
from v9.delta.contracts import DeltaRefusal

ROUTES = ("/project/funding/debt", "/project/funding/search", "/project/funding/undated")
STATE_KEYS = {"/project/funding/debt": ("plan", "go", "basis", "ref", "xd", "cd", "win") + tuple(f"inst_{i}{s}" for i in (1, 2, 3) for s in ("", "_obs"))
              + tuple(f"tr_{j}_{k}" for j in (1, 2, 3) for k in ("ins", "kind", "ob", "date", "state", "amt", "grace", "acc", "cure")),
              "/project/funding/search": ("plan", "go") + tuple(f"sv_{i}_{k}" for i in (1, 2, 3) for k in ("name", "where", "id", "field", "vals", "where2", "id2", "field2", "vals2")),
              "/project/funding/undated": ("plan", "go")}
e = K.esc


def _tr(lang, en, fr):
    return _frtypo.fr(fr) if lang == "fr" else en


W = {"debt": ("Debt terms (what if)", "Modalités de dette (et si)"), "search": ("Combinations of assumptions", "Combinaisons d’hypothèses"),
     "undated": ("Undated receipts under stated limits", "Encaissements sans date selon des limites indiquées"),
     "lead": ("A reading of the plan under inputs you type here. Nothing is saved; the plan, its answer and its fingerprint stay as they are.",
              "Une lecture du plan selon les données saisies ici. Rien n’est enregistré ; le plan, sa réponse et son empreinte restent inchangés."),
     "plan": ("Plan", "Plan"), "choose": ("Choose", "Choisir"), "run": ("Show the reading", "Afficher la lecture"), "back": ("Back to the plan", "Retour au plan")}


def w_(k, lang):
    return _frtypo.fr(W[k][1]) if lang == "fr" else W[k][0]


def _num_in(s, what, code):
    t = (s or "").strip().replace(" ", "").replace(" ", "").replace(" ", "")
    if "," in t and "." not in t:
        t = t.replace(",", ".")
    if not re.fullmatch(r"-?\d+(\.\d+)?", t):
        raise DeltaRefusal(code, f"{what}: {s!r} is not a number")
    return t


def _int_in(s, what, code):
    t = (s or "0").strip()
    if not t.isdecimal():
        raise DeltaRefusal(code, f"{what}: {s!r} is not a whole number of days")
    return int(t)


def _refusal_html(exc, lang):
    from v9.delta import funding_view as FV
    return f'<p class="flash" role="alert" data-refusal="{e(exc.code)}">{e(FV.refusal(exc, lang))}</p>'


def _head(desk, lang, q, path, key):
    rec = V._pid(desk, q); pid = rec["id"]; plan_id = V.q1(q, "plan"); st = R.ResearchStore(desk.root)
    from v9.delta import funding_view as FV
    plans = FV._plans(desk, pid)
    sel = V.fm(path, lang, V.hid("pid", pid) + f'<label>{e(w_("plan", lang))}<select name="plan">' + "".join(f'<option value="{K.esc_exact(r_["id"])}"{" selected" if r_["id"] == plan_id else ""}>{e(r_["name"])}</option>' for r_ in plans) + "</select></label>",
               "", button=w_("choose", lang), method="get")
    out = [f'<h1>{e(w_(key, lang))}</h1><p>{e(w_("lead", lang))}</p>', FV._nav(lang, pid, plan_id), sel]
    r_ = None
    if plan_id:
        if plan_id not in {p_["id"] for p_ in plans}:
            if not st.history(plan_id):                                             # R03-49 lead (R0349-WJ-R3): an unknown plan is not there (404, desk.FUNDING_PLAN_ABSENT)
                raise DeltaRefusal("FUNDING_PLAN", f"no funding plan '{str(plan_id)[:80]}' in this workspace")
            raise DeltaRefusal("FUNDING_PLAN", "choose a current plan from this project")
        r_ = st.history(plan_id)[-1]
    return rec, pid, plan_id, r_, out


def _foot(lang, pid, plan_id):
    return f'<p>{V.a("/project/funding", lang, w_("back", lang), pid=pid, plan=plan_id)}</p>'


def _field(name, label, q, size=12):
    return f'<label>{e(label)} <input name="{e(name)}" value="{K.esc_exact(V.q1(q, name))}" size="{size}"></label> '


def _select(name, label, q, opts):
    cur = V.q1(q, name)
    return f'<label>{e(label)} <select name="{e(name)}">' + "".join(f'<option value="{K.esc_exact(v)}"{" selected" if v == cur else ""}>{e(t)}</option>' for v, t in opts) + "</select></label> "


# ---------------------------------------------------------------- debt terms
def debt_terms_from_query(q, plan) -> dict:
    g = lambda k: V.q1(q, k).strip()  # noqa: E731
    c = "DEBT_TERMS_INPUT"
    ins = {}
    for i in (1, 2, 3):
        n = g(f"inst_{i}")
        if n:
            ins[n] = {"obligations": [x.strip() for x in g(f"inst_{i}_obs").split(",") if x.strip()]}
    trig = []
    for j in (1, 2, 3):
        k = g(f"tr_{j}_kind")
        if not k:
            continue
        on = {"kind": k}
        if k == "MISSED_PAYMENT":
            on["obligation"] = g(f"tr_{j}_ob")
        elif k == "STATED_EVENT":
            on.update(date=g(f"tr_{j}_date"), state=g(f"tr_{j}_state") or "UNKNOWN")
        elif k == "MIN_CASH":
            on["amount"] = _num_in(g(f"tr_{j}_amt"), f"trigger T{j} minimum", c)
        trig.append({"id": f"T{j}", "instrument": g(f"tr_{j}_ins"), "on": on, "grace_days": _int_in(g(f"tr_{j}_grace"), f"trigger T{j}", c),
                     "accelerates": g(f"tr_{j}_acc") == "1", "cure": {"state": g(f"tr_{j}_cure") or "NOT_CURED"}})
    xd = []
    for part in [x.strip() for x in g("xd").split(",") if x.strip()]:
        m = re.fullmatch(r"([^>:]+)>([^>:]+)(?::(\d+))?", part)
        if not m:
            raise DeltaRefusal(c, f"cross-acceleration link {part!r}: write FROM>TO or FROM>TO:days")
        xd.append({"from": m[1].strip(), "to": m[2].strip(), "grace_days": int(m[3] or 0)})
    cd = []
    for part in [x.strip() for x in g("cd").split(",") if x.strip()]:
        m = re.fullmatch(r"([^>]+)>([^>]+)", part)
        if not m:
            raise DeltaRefusal(c, f"conditional draw {part!r}: write ACTION>TRIGGER")
        cd.append({"action": m[1].strip(), "unless_trigger": m[2].strip()})
    win = []
    for part in [x.strip() for x in g("win").split(",") if x.strip()]:
        m = re.fullmatch(r"(\d{4}-\d{2}-\d{2})\.\.(\d{4}-\d{2}-\d{2})", part)
        if not m:
            raise DeltaRefusal(c, f"window {part!r}: write YYYY-MM-DD..YYYY-MM-DD")
        win.append([m[1], m[2]])
    t = {"schema": DT.SCHEMA, "basis": g("basis") or "ASSUMPTION", "instruments": ins, "triggers": trig, "cross_default": xd, "conditional_draws": cd, "windows": win}
    if g("ref"):
        t["ref"] = g("ref")
    return t


def _debt_form(lang, pid, plan_id, plan, q):
    obs = ", ".join(o["id"] for o in plan.get("obligations") or [])
    kinds = [("", "—"), ("MISSED_PAYMENT", _tr(lang, "a listed payment is missed", "un paiement listé est manqué")), ("STATED_EVENT", _tr(lang, "a stated event", "un événement indiqué")),
             ("MIN_CASH", _tr(lang, "cash below a minimum", "trésorerie sous un minimum"))]
    states = [("UNKNOWN", _tr(lang, "unknown (both)", "inconnu (les deux)")), ("TRUE", _tr(lang, "occurs", "survient")), ("FALSE", _tr(lang, "does not occur", "ne survient pas"))]
    cures = [("NOT_CURED", _tr(lang, "not cured", "non corrigé")), ("CURED", _tr(lang, "cured", "corrigé")), ("UNKNOWN", _tr(lang, "unknown (both)", "inconnu (les deux)"))]
    body = V.hid("pid", pid) + V.hid("plan", plan_id) + V.hid("go", "1")
    body += f'<p class="mut">{e(_tr(lang, "Listed payments of this plan", "Paiements listés de ce plan") + _frtypo.colon(lang) + " ")}{e(obs)}</p>'
    body += _select("basis", _tr(lang, "Basis", "Base"), q, [("ASSUMPTION", _tr(lang, "assumption", "hypothèse")), ("SOURCE", _tr(lang, "a source", "une source"))]) + _field("ref", _tr(lang, "Source reference", "Référence de la source"), q, 30)
    for i in (1, 2, 3):
        body += "<div>" + _field(f"inst_{i}", _tr(lang, f"Instrument {i}", f"Instrument {i}"), q, 8) + _field(f"inst_{i}_obs", _tr(lang, "its payments (ids, commas)", "ses paiements (identifiants, virgules)"), q, 24) + "</div>"
    for j in (1, 2, 3):
        body += (f"<fieldset><legend>{e(_tr(lang, f'Trigger T{j}', f'Déclencheur T{j}'))}</legend>" + _field(f"tr_{j}_ins", _tr(lang, "instrument", "instrument"), q, 8)
                 + _select(f"tr_{j}_kind", _tr(lang, "when", "quand"), q, kinds) + _field(f"tr_{j}_ob", _tr(lang, "payment id", "identifiant du paiement"), q, 8)
                 + _field(f"tr_{j}_date", _tr(lang, "event date", "date de l’événement"), q, 10) + _select(f"tr_{j}_state", _tr(lang, "event", "événement"), q, states)
                 + _field(f"tr_{j}_amt", _tr(lang, "minimum cash", "trésorerie minimale"), q, 8) + _field(f"tr_{j}_grace", _tr(lang, "grace (days)", "délai de grâce (jours)"), q, 4)
                 + _select(f"tr_{j}_acc", _tr(lang, "accelerates", "devance l’échéance"), q, [("", _tr(lang, "no", "non")), ("1", _tr(lang, "yes", "oui"))])
                 + _select(f"tr_{j}_cure", _tr(lang, "cure", "correction"), q, cures) + "</fieldset>")
    body += _field("xd", _tr(lang, "Cross-acceleration links: when A is accelerated, B is too (A>B or A>B:days, commas)", "Liens d’exigibilité anticipée croisée : si A devient exigible, B aussi (A>B ou A>B:jours, virgules)"), q, 30)
    body += _field("cd", _tr(lang, "Draws lost after a trigger (ACTION>T1, commas)", "Tirages perdus après un déclencheur (ACTION>T1, virgules)"), q, 30)
    body += _field("win", _tr(lang, "Maturity windows (YYYY-MM-DD..YYYY-MM-DD, commas)", "Fenêtres d’échéance (AAAA-MM-JJ..AAAA-MM-JJ, virgules)"), q, 40)
    return V.fm("/project/funding/debt", lang, body, "", button=w_("run", lang), method="prg")   # R03-52 xj (XJ-PRG-01)


def _risk_html(plan, terms, lang, pid, plan_id) -> str:
    """The same reading as findings of the risk scan's original families (riskscan.scan_debt_terms), rendered like the project risk page."""
    from v9.delta import riskscan as RS, riskscan_view as RV
    fs = RS.scan_debt_terms(plan, terms, source={"id": plan_id, "name": plan_id})
    for n, f in enumerate(fs, 1):
        f["n"] = n
    h = _tr(lang, "Risks under these terms (not saved, not in the project scan)", "Risques selon ces modalités (non enregistrés, hors de l’analyse du projet)")
    if not fs:
        return f'<section data-debt-risks="0"><h2>{e(h)}</h2><p>{e(_tr(lang, "No acceleration, minimum-balance breach or lost draw in any counterfactual of these terms.", "Aucune exigibilité anticipée, aucun solde minimal franchi ni tirage perdu dans les contrefactuels de ces modalités."))}</p></section>'
    return f'<section data-debt-risks="{len(fs)}"><h2>{e(h)}</h2>' + "".join(RV._item_html(f, lang, full=True, hid=f"dt{f['n']}") for f in fs) + "</section>"


def v_debt(desk, lang, q, csrf, flash=None):
    from v9.delta import funding_view as FV
    rec, pid, plan_id, r_, out = _head(desk, lang, q, "/project/funding/debt", "debt")
    if r_ is not None:
        plan = F.plan_body(r_)
        out.append(_debt_form(lang, pid, plan_id, plan, q))
        if V.q1(q, "go"):
            try:
                terms = debt_terms_from_query(q, plan)
                out.append(DT.html(DT.run(plan, terms), lang, esc=e, num=_numf(lang)))
                out.append(_risk_html(plan, terms, lang, pid, plan_id))
            except DeltaRefusal as exc:
                out.append(_refusal_html(exc, lang))
    return FV.shell(lang, w_("debt", lang), "".join(out) + _foot(lang, pid, plan_id), q, flash=flash)


# ---------------------------------------------------------------- multi-variable search
WHERE = (("receipt", ("a receipt", "un encaissement")), ("action", ("a financing action", "une action de financement")), ("obligation", ("a payment", "un paiement")), ("pool", ("an opening pool", "une réserve d’ouverture")))


def _current(plan, where, id_, field):
    items = (plan.get("opening") or {}).get("pools") or [] if where == "pool" else plan.get({"receipt": "receipts", "action": "actions", "obligation": "obligations"}.get(where, "")) or []
    hit = [x for x in items if x.get("key" if where == "pool" else "id") == id_]
    return None if len(hit) != 1 else hit[0].get(field)


def search_spec_from_query(q, plan, lang) -> dict:
    g = lambda k: V.q1(q, k).strip()  # noqa: E731
    c = "SEARCH_INPUT"; vs = []
    for i in (1, 2, 3):
        if not g(f"sv_{i}_id"):
            continue
        name = g(f"sv_{i}_name") or f"V{i}"
        legs = [(g(f"sv_{i}_where"), g(f"sv_{i}_id"), g(f"sv_{i}_field") or "amount", [x.strip() for x in g(f"sv_{i}_vals").split(";") if x.strip()])]
        if g(f"sv_{i}_id2"):
            legs.append((g(f"sv_{i}_where2"), g(f"sv_{i}_id2"), g(f"sv_{i}_field2") or "amount", [x.strip() for x in g(f"sv_{i}_vals2").split(";") if x.strip()]))
        if not legs[0][3] or len({len(l_[3]) for l_ in legs}) != 1:
            raise DeltaRefusal(c, f"{name}: list values separated by ';' (a linked field lists the same number of values)")
        for w, id_, f, vals in legs:
            if w not in dict(WHERE):
                raise DeltaRefusal(c, f"{name}: {w!r} is not one of receipt, action, obligation, pool")
            if f in ("amount", "gross"):
                for n_, v in enumerate(vals):
                    vals[n_] = _num_in(v, f"{name} value", c)
        cur = tuple(str(_current(plan, w, id_, f)) for w, id_, f, _v in legs)
        rows = list(zip(*[l_[3] for l_ in legs]))
        if cur in rows:
            ci = rows.index(cur)
        else:
            rows.insert(0, cur); ci = 0
        opts = [{"label": " / ".join(r) + (_tr(lang, " (as stated)", " (tel qu’indiqué)") if n == ci else ""), "set": [{"where": w, "id": id_, "field": f, "value": v} for (w, id_, f, _v), v in zip(legs, r)]} for n, r in enumerate(rows)]
        vs.append({"name": name, "current": ci, "options": opts})
    if not vs:
        raise DeltaRefusal(c, "name at least one item and its values")
    return {"schema": MS.SCHEMA, "variables": vs}


def _search_form(lang, pid, plan_id, plan, q):
    ids = {"receipt": [r["id"] for r in plan.get("receipts") or []], "action": [a["id"] for a in plan.get("actions") or []], "obligation": [o["id"] for o in plan.get("obligations") or []],
           "pool": [p["key"] for p in (plan.get("opening") or {}).get("pools") or []]}
    body = V.hid("pid", pid) + V.hid("plan", plan_id) + V.hid("go", "1")
    body += "<p class=\"mut\">" + e("; ".join(f"{_tr(lang, *dict(WHERE)[k])}{_frtypo.colon(lang)} {', '.join(v)}" for k, v in ids.items() if v)) + "</p>"
    wh = [(k, v[1 if lang == "fr" else 0]) for k, v in WHERE]
    for i in (1, 2, 3):
        body += (f"<fieldset><legend>{e(_tr(lang, f'Variable {i}', f'Variable {i}'))}</legend>" + _field(f"sv_{i}_name", _tr(lang, "name", "nom"), q, 8) + _select(f"sv_{i}_where", _tr(lang, "item", "élément"), q, wh)
                 + _field(f"sv_{i}_id", _tr(lang, "id", "identifiant"), q, 8) + _field(f"sv_{i}_field", _tr(lang, "field (amount, gross, date)", "champ (amount, gross, date)"), q, 8)
                 + _field(f"sv_{i}_vals", _tr(lang, "values (;)", "valeurs (;)"), q, 24) + "<br>" + _select(f"sv_{i}_where2", _tr(lang, "linked item", "élément lié"), q, wh)
                 + _field(f"sv_{i}_id2", _tr(lang, "id", "identifiant"), q, 8) + _field(f"sv_{i}_field2", _tr(lang, "field", "champ"), q, 8) + _field(f"sv_{i}_vals2", _tr(lang, "values (;)", "valeurs (;)"), q, 24) + "</fieldset>")
    return V.fm("/project/funding/search", lang, body, "", button=w_("run", lang), method="prg")   # R03-52 xj (XJ-PRG-01)


def v_search(desk, lang, q, csrf, flash=None):
    from v9.delta import funding_view as FV
    rec, pid, plan_id, r_, out = _head(desk, lang, q, "/project/funding/search", "search")
    if r_ is not None:
        plan = F.plan_body(r_)
        out.append(_search_form(lang, pid, plan_id, plan, q))
        if V.q1(q, "go"):
            try:
                out.append(MS.html(MS.run(plan, search_spec_from_query(q, plan, lang)), lang, esc=e))
            except DeltaRefusal as exc:
                out.append(_refusal_html(exc, lang))
    return FV.shell(lang, w_("search", lang), "".join(out) + _foot(lang, pid, plan_id), q, flash=flash)


# ---------------------------------------------------------------- undated receipts under stated bounds
def _undated_items(plan):
    return [r for r in plan.get("receipts") or [] if not r.get("date") or r.get("timing") == "UNKNOWN"]


def _bounds_from_query(q, und) -> dict:
    bounds = {}
    for r in und:
        v = (V.q1(q, f'ub_{r["id"]}') or "").strip()
        if v:
            bounds[r["id"]] = {"max_amount": _num_in(v, f'{r["id"]} maximum', "UNDATED_BOUND_INPUT"), "basis": V.q1(q, f'ubb_{r["id"]}') or "ASSUMPTION"}
            if bounds[r["id"]]["basis"] == "SOURCE":
                ref = (V.q1(q, f'ubr_{r["id"]}') or "").strip()
                if not ref:
                    raise DeltaRefusal("FPLAN_INPUT", f'{r["id"]}: a bound with a source names that source')
                bounds[r["id"]]["ref"] = R.clean_text(ref, 200)
            elif bounds[r["id"]]["basis"] != "ASSUMPTION":
                raise DeltaRefusal("FPLAN_INPUT", f'{r["id"]}: choose a listed basis')
    return bounds


def undated_draft(parent_body: dict, bounds: dict) -> dict:
    """R03-49 wx: the parent version as a /4.1 draft carrying the stated bounds (yuclaw.fplan-undated-bounds/1); every other field unchanged.
    Only an exact plan (/4 or /4.1) may carry them; an older plan is first saved under the exact contract by its own explicit edit."""
    from v9.delta import fstated as S, undated as _UD
    if not bounds:
        raise DeltaRefusal("FPLAN_INPUT", "state a maximum amount for at least one receipt of unknown date; nothing was saved")
    p = S.draft(parent_body, parent_body.get("allocation"), parent_body.get("sameday_reading"))
    p["undated_bounds"] = {"schema": _UD.SAVED_SCHEMA, "bounds": bounds}
    F.validate(p)
    return p


def _query_from_bounds(x: dict) -> dict:
    q = {}
    for k, b in (x.get("bounds") or {}).items():
        q[f"ub_{k}"] = [str(b["max_amount"])]; q[f"ubb_{k}"] = [b["basis"]]
        if b.get("ref"):
            q[f"ubr_{k}"] = [b["ref"]]
    return q


UW = {"en": {"save": "Save these bounds with the plan (a new plan version; nothing is saved until you confirm)", "saved": "Bounds saved with plan version {rev}; shown again below, beside the default reading.",
             "exact": "Saving bounds needs an exact version of this plan (Edit, tick exact, Preview, Save); the reading below is not saved.", "ref": "source (if the basis is a source)",
             "changed": "The bounds below differ from the ones saved with this version: they are not saved until you confirm."},
      "fr": {"save": "Enregistrer ces bornes avec le plan (une nouvelle version du plan ; rien n’est enregistré avant votre confirmation)", "saved": "Bornes enregistrées avec la version {rev} du plan ; affichées de nouveau ci-dessous, à côté de la lecture par défaut.",
             "exact": "Enregistrer des bornes exige une version exacte de ce plan (Modifier, cocher exact, Aperçu, Enregistrer) ; la lecture ci-dessous n’est pas enregistrée.", "ref": "source (si la base est une source)",
             "changed": "Les bornes ci-dessous diffèrent de celles enregistrées avec cette version : elles ne sont enregistrées qu’après votre confirmation."}}
_frtypo.fr_tables(UW)


def v_undated(desk, lang, q, csrf, flash=None):
    from v9.delta import funding_view as FV, undated as _UD
    rec, pid, plan_id, r_, out = _head(desk, lang, q, "/project/funding/undated", "undated")
    if r_ is not None:
        plan = F.plan_body(r_); L = UW["fr" if lang == "fr" else "en"]
        und = _undated_items(plan); saved = plan.get("undated_bounds")
        if saved and not V.q1(q, "go"):                                      # R03-49 wx: reopen with the bounds saved on this version
            q = dict(q, go=["1"], **_query_from_bounds(saved))
            out.append(f'<p class="flash" role="status" data-undated-saved="{e(str(r_["revision"]))}">{e(L["saved"].format(rev=r_["revision"]))}</p>')
        if not und:
            out.append(f'<p data-undated-bound="NONE">{e(_tr(lang, "This plan lists no receipt of unknown date.", "Ce plan ne liste aucun encaissement de date inconnue."))}</p>')
        else:
            body = V.hid("pid", pid) + V.hid("plan", plan_id) + V.hid("go", "1")
            for r in und:
                body += ("<div>" + e(f'{r["id"]} ({r.get("label") or ""})') + " " + _field(f'ub_{r["id"]}', _tr(lang, "at most", "au plus"), q, 10)
                         + _select(f'ubb_{r["id"]}', _tr(lang, "basis", "base"), q, [("ASSUMPTION", _tr(lang, "assumption", "hypothèse")), ("SOURCE", _tr(lang, "a source", "une source"))])
                         + _field(f'ubr_{r["id"]}', L["ref"], q, 24) + "</div>")
            out.append(V.fm("/project/funding/undated", lang, body, "", button=w_("run", lang), method="prg"))   # R03-52 xj (XJ-PRG-01)
            if V.q1(q, "go"):
                try:
                    bounds = _bounds_from_query(q, und)
                    base = {k: v for k, v in plan.items() if k != "undated_bounds"}
                    rd = dict(_UD.reading(base, bounds), saved=bool(saved and saved["bounds"] == bounds))
                    out.append(_UD.side_by_side(rd, lang, esc=e))
                    if saved and saved["bounds"] != bounds:
                        out.append(f'<p class="una" data-undated-unsaved="1">{e(L["changed"])}</p>')
                    if bounds and not (saved and saved["bounds"] == bounds):
                        if F.sem(plan) not in (F.SEMANTICS_V4, F.SEMANTICS_V4S):
                            out.append(f'<p class="mut" data-undated-save="NEEDS_EXACT">{e(L["exact"])}</p>')
                        else:
                            pv = F.preview(undated_draft(plan, bounds), target=r_)
                            hidden = "".join(V.hid(k, V.q1(q, k)) for k in q if k.startswith(("ub_", "ubb_", "ubr_")) and V.q1(q, k))
                            out.append(f'<form method="post" action="{e(K.href("/project/funding/undated/save", lang, {}))}" data-undated-save="1">' + V.hid("csrf", csrf) + V.hid("pid", pid)
                                       + V.hid("plan", r_["id"]) + V.hid("rev", str(r_["revision"])) + V.hid("token", pv["token"]) + hidden + f'<button>{e(L["save"])}</button></form>')
                except DeltaRefusal as exc:
                    out.append(_refusal_html(exc, lang))
    return FV.shell(lang, w_("undated", lang), "".join(out) + _foot(lang, pid, plan_id), q, flash=flash)


def post_undated(desk, form, lang, csrf):
    """POST /project/funding/undated/save (R03-49 wx): the confirmation. A new plan version carrying the bounds; the parent is unchanged.
    The token binds the exact draft and the parent revision (FPLAN_STALE_PREVIEW / FPLAN_STALE_TARGET); refused -> the page again (409), form kept."""
    st = R.ResearchStore(desk.root); q = {k: [v] for k, v in form.items() if k not in ("csrf", "token", "rev")}
    try:
        from v9.delta import rproject as P
        pid = P.get(desk, form["pid"])["id"]
        parent = st.get(form["plan"], int(form["rev"]))
        if parent.get("kind") != "FUNDING_PLAN" or parent["body"].get("project") != pid:
            raise DeltaRefusal("FUNDING_PLAN", "choose a current plan from this project")
        pb = F.plan_body(parent)
        draft = undated_draft(pb, _bounds_from_query(q, _undated_items(pb)))
        r_ = F.save(desk, draft, form.get("token", ""), parent=parent, project=pid, name=parent["name"])
        return ("redirect", K.href("/project/funding/undated", lang, {"pid": pid, "plan": r_["id"]}))
    except (DeltaRefusal, ValueError, KeyError) as exc:
        from v9.delta import funding_view as FV, web as _web
        if _web._stored_fault(exc, form):
            raise
        msg = FV.refusal(exc, lang) if isinstance(exc, DeltaRefusal) else ("Saisie invalide : " if lang == "fr" else "Invalid input: ") + str(exc)
        try:
            return ("html", 409, v_undated(desk, lang, dict(q, go=["1"]), csrf, flash=msg))
        except (DeltaRefusal, ValueError, KeyError):
            return ("html", 409, FV.shell(lang, "YUCLAW", f'<p class="flash" role="alert">{e(msg)}</p>', {}))


VIEWS = {"/project/funding/debt": v_debt, "/project/funding/search": v_search, "/project/funding/undated": v_undated}


# ================================================================ R03-49 wd (order 3C): saved financing terms (debt /2 and dilution)
# The debt page keeps every R03-48 field and reading above; it adds the /2 fields (interest, fees, cure periods, conditional availability,
# legal and unsupported terms) and a preview -> confirm save of the terms WITH the plan version (fterms.py, NOTE yuclaw.plan-financing-terms/1).
# The dilution page (/project/funding/dilution) reads warrants and variable-price conversions over the plan (warrants.reading) and saves them
# the same way. A GET page never writes; only the POST confirmation saves, with the CSRF token, the preview token and the target revision.
from v9.delta import fterms as FTM, warrants as WR  # noqa: E402

DEBT2_KEYS = (("pfx",) + tuple(f"inst_{i}_{k}" for i in (1, 2, 3) for k in ("src", "dc", "rates", "from", "to", "pay", "run", "rnd", "rule", "fee", "fdc", "legal", "lb", "lr"))
              + tuple(f"tr_{j}_cdays" for j in (1, 2, 3)) + tuple(f"av_{k}_{f}" for k in (1, 2) for f in ("act", "cond", "state")) + ("unsup", "conc"))
DIL_KEYS = ("plan", "go", "basis", "ref", "shares", "cashb", "prices") + tuple(f"d_{i}_{k}" for i in (1, 2, 3) for k in ("kind", "id", "w", "k", "x", "exp", "on", "meth", "frule", "fprice", "lim", "red", "redp", "prin", "disc", "flo", "cap", "part", "from"))
STATE_KEYS["/project/funding/debt"] = STATE_KEYS["/project/funding/debt"] + DEBT2_KEYS
STATE_KEYS["/project/funding/dilution"] = DIL_KEYS
ROUTES = ROUTES + ("/project/funding/dilution",)
W["dilution"] = ("Warrants and conversions", "Bons de souscription et conversions")
W["save"] = ("Save these terms with the plan", "Enregistrer ces modalités avec le plan")
DCS = [("", "—")] + [(d_, d_) for d_ in FTM.DAY_COUNTS]


def _pfx(q) -> bool:
    return V.q1(q, "pfx") == "2"


def _xnum(v, lang):
    """An exact amount: a fraction is shown as its decimal to 6 places marked approximate, with the exact fraction beside it."""
    if v in (None, ""):
        return "—"
    s = str(v)
    if "/" in s:
        f = FTM._fr(s); d6 = (FTM.D(f.numerator) / FTM.D(f.denominator)).quantize(FTM.D("0.000001"))
        return f"≈ {V.num(str(d6), lang)} ({s})"
    return V.num(s, lang)


def _pct(v, lang):
    if v in (None, ""):
        return "—"
    f = FTM._fr(v); d2 = (FTM.D(f.numerator) * 100 / FTM.D(f.denominator)).quantize(FTM.D("0.01"))
    s = format(d2.normalize(), "f")
    return (s.replace(".", ",") + " %") if lang == "fr" else s + " %"


def debt_terms2_from_query(q, plan) -> dict:
    """The /2 statement typed on the page: every R03-48 field (debt_terms_from_query) plus the /2 fields."""
    g = lambda k: V.q1(q, k).strip()  # noqa: E731
    c = "DEBT_TERMS_INPUT"; t1 = debt_terms_from_query(q, plan); t = dict(t1, schema=FTM.SCHEMA2)
    names = {i: g(f"inst_{i}") for i in (1, 2, 3)}
    for i, n in names.items():
        if not n or n not in t["instruments"]:
            continue
        v = t["instruments"][n]; src = g(f"inst_{i}_src")
        if src:
            m = re.fullmatch(r"([FI]):(.+)", src)
            if not m:
                raise DeltaRefusal(c, f"instrument {n}: choose its principal (a facility or an instrument of this plan)")
            v["principal_source"] = {"facility" if m[1] == "F" else "instrument": m[2]}
        if g(f"inst_{i}_dc") or g(f"inst_{i}_rates"):
            rates = []
            for part in [x.strip() for x in g(f"inst_{i}_rates").split(";") if x.strip()]:
                mm = re.fullmatch(r"(\d{4}-\d{2}-\d{2})\s*=\s*(.+)", part)
                if not mm:
                    raise DeltaRefusal(c, f"instrument {n}: write each rate period as YYYY-MM-DD=0.08 (annual rate as a decimal), separated by ';'")
                rates.append({"from": mm[1], "rate": _num_in(mm[2], f"instrument {n} rate", c)})
            it = {"day_count": g(f"inst_{i}_dc"), "rates": rates, "cash_run": g(f"inst_{i}_run") or "REPORT_ONLY"}
            for k, f_ in (("start", "from"), ("end", "to")):
                if g(f"inst_{i}_{f_}"):
                    it[k] = g(f"inst_{i}_{f_}")
            pays = [x.strip() for x in g(f"inst_{i}_pay").split(",") if x.strip()]
            if pays:
                it["pay_dates"] = pays
            if g(f"inst_{i}_rnd"):
                it["payment_rounding"] = {"places": _int_in(g(f"inst_{i}_rnd"), f"instrument {n} rounding places", c), "rule": g(f"inst_{i}_rule") or "HALF_EVEN"}
            v["interest"] = it
        if g(f"inst_{i}_fee"):
            v["commitment_fee"] = {"rate": _num_in(g(f"inst_{i}_fee"), f"instrument {n} commitment fee", c), "day_count": g(f"inst_{i}_fdc")}
        if g(f"inst_{i}_legal"):
            mm = re.fullmatch(r"([A-Z_]+)\s*:\s*(.+)", g(f"inst_{i}_legal"))
            if not mm:
                raise DeltaRefusal(c, f"instrument {n}: write a legal term as KIND: words (PRIORITY, GUARANTEE, RECOURSE, SECURITY, SUBORDINATION, OTHER_LEGAL)")
            lg = {"kind": mm[1], "text": mm[2], "basis": g(f"inst_{i}_lb") or ""}
            if g(f"inst_{i}_lr"):
                lg["ref"] = g(f"inst_{i}_lr")
            v["legal"] = [lg]
    for j, tr in zip([j for j in (1, 2, 3) if g(f"tr_{j}_kind")], t["triggers"]):
        if g(f"tr_{j}_cdays"):
            tr["cure_days"] = _int_in(g(f"tr_{j}_cdays"), f"trigger T{j} cure period", c)
    for k in (1, 2):
        if g(f"av_{k}_act"):
            t["conditional_draws"] = list(t["conditional_draws"]) + [{"action": g(f"av_{k}_act"), "available_if": {"condition": g(f"av_{k}_cond"), "state": g(f"av_{k}_state") or "UNKNOWN", "basis": t["basis"], **({"ref": t["ref"]} if t.get("ref") else {})}}]
    uns = [x.strip() for x in g("unsup").split(";") if x.strip()]
    if uns:
        t["unsupported"] = [{"term": u, "basis": t["basis"], **({"ref": t["ref"]} if t.get("ref") else {})} for u in uns]
    if g("conc"):
        t["concentration_threshold"] = _num_in(g("conc"), "concentration threshold", c)
    return t


def query_from_debt(t: dict) -> dict:
    """The page fields that state saved /2 terms again (reopen without losing a selected term)."""
    q = {"go": "1", "pfx": "2", "basis": t.get("basis") or "ASSUMPTION"}
    if t.get("ref"):
        q["ref"] = t["ref"]
    for i, (n, v) in enumerate(list((t.get("instruments") or {}).items())[:3], 1):
        q[f"inst_{i}"] = n; q[f"inst_{i}_obs"] = ", ".join(v.get("obligations") or [])
        src = v.get("principal_source") or {}
        if src:
            q[f"inst_{i}_src"] = ("F:" + src["facility"]) if src.get("facility") else ("I:" + src["instrument"])
        it = v.get("interest")
        if it:
            q[f"inst_{i}_dc"] = it["day_count"]; q[f"inst_{i}_rates"] = "; ".join(f'{r_["from"]}={r_["rate"]}' for r_ in it["rates"]); q[f"inst_{i}_run"] = it.get("cash_run", "REPORT_ONLY")
            q[f"inst_{i}_from"] = it.get("start") or ""; q[f"inst_{i}_to"] = it.get("end") or ""; q[f"inst_{i}_pay"] = ", ".join(it.get("pay_dates") or [])
            if it.get("payment_rounding"):
                q[f"inst_{i}_rnd"] = str(it["payment_rounding"]["places"]); q[f"inst_{i}_rule"] = it["payment_rounding"]["rule"]
        if v.get("commitment_fee"):
            q[f"inst_{i}_fee"] = v["commitment_fee"]["rate"]; q[f"inst_{i}_fdc"] = v["commitment_fee"]["day_count"]
        if v.get("legal"):
            lg = v["legal"][0]; q[f"inst_{i}_legal"] = f'{lg["kind"]}: {lg["text"]}'; q[f"inst_{i}_lb"] = lg["basis"]; q[f"inst_{i}_lr"] = lg.get("ref") or ""
    for j, tr in enumerate([x for x in t.get("triggers") or []][:3], 1):
        on = tr.get("on") or {}
        q[f"tr_{j}_ins"] = tr.get("instrument") or ""; q[f"tr_{j}_kind"] = on.get("kind") or ""; q[f"tr_{j}_ob"] = on.get("obligation") or ""; q[f"tr_{j}_date"] = on.get("date") or ""
        q[f"tr_{j}_state"] = on.get("state") or "UNKNOWN"; q[f"tr_{j}_amt"] = str(on.get("amount") or ""); q[f"tr_{j}_grace"] = str(tr.get("grace_days") or 0)
        q[f"tr_{j}_acc"] = "1" if tr.get("accelerates") else ""; q[f"tr_{j}_cure"] = (tr.get("cure") or {}).get("state") or "NOT_CURED"
        if tr.get("cure_days") is not None:
            q[f"tr_{j}_cdays"] = str(tr["cure_days"])
    q["xd"] = ", ".join(f'{x["from"]}>{x["to"]}' + (f':{x["grace_days"]}' if x.get("grace_days") else "") for x in t.get("cross_default") or [])
    q["cd"] = ", ".join(f'{x["action"]}>{x["unless_trigger"]}' for x in t.get("conditional_draws") or [] if x.get("unless_trigger"))
    for k, x in enumerate([x for x in t.get("conditional_draws") or [] if x.get("available_if")][:2], 1):
        q[f"av_{k}_act"] = x["action"]; q[f"av_{k}_cond"] = x["available_if"]["condition"]; q[f"av_{k}_state"] = x["available_if"]["state"]
    q["win"] = ", ".join(f"{a}..{b}" for a, b in t.get("windows") or [])
    q["unsup"] = "; ".join(u["term"] for u in t.get("unsupported") or [])
    if t.get("concentration_threshold") is not None:
        q["conc"] = str(t["concentration_threshold"])
    return {k: [v] for k, v in q.items() if v not in (None,)}


def _debt2_form_fields(lang, plan, q):
    srcs = [("", "—")] + [(f'F:{f["id"]}', _tr(lang, f'facility {f["id"]}', f'facilité {f["id"]}')) for f in plan.get("facilities") or []] + [(f'I:{i["id"]}', _tr(lang, f'instrument {i["id"]}', f'instrument {i["id"]}')) for i in plan.get("instruments") or []]
    runs = [("REPORT_ONLY", _tr(lang, "report only", "afficher seulement")), ("ADD_AS_PAYMENTS", _tr(lang, "add as payments (a copy of the plan)", "ajouter comme paiements (une copie du plan)"))]
    rules = [("HALF_EVEN", _tr(lang, "half to even", "au pair le plus proche")), ("HALF_UP", _tr(lang, "half up", "demi vers le haut")), ("DOWN", _tr(lang, "down", "vers le bas"))]
    body = V.hid("pfx", "2") + f'<h2>{e(_tr(lang, "Interest, fees and legal terms", "Intérêts, frais et modalités juridiques"))}</h2>'
    for i in (1, 2, 3):
        body += (f"<fieldset><legend>{e(_tr(lang, f'Instrument {i}: interest and fees', f'Instrument {i} : intérêts et frais'))}</legend>"
                 + _select(f"inst_{i}_src", _tr(lang, "principal from", "principal tiré de"), q, srcs) + _select(f"inst_{i}_dc", _tr(lang, "day count", "base de calcul des jours"), q, DCS)
                 + _field(f"inst_{i}_rates", _tr(lang, "annual rates (YYYY-MM-DD=0.08; …)", "taux annuels (AAAA-MM-JJ=0,08 ; …)"), q, 30)
                 + _field(f"inst_{i}_from", _tr(lang, "accrual from", "intérêts courus du"), q, 10) + _field(f"inst_{i}_to", _tr(lang, "to", "au"), q, 10)
                 + _field(f"inst_{i}_pay", _tr(lang, "interest payment dates (commas)", "dates de paiement des intérêts (virgules)"), q, 30)
                 + _select(f"inst_{i}_run", _tr(lang, "in the cash run", "dans le déroulé de trésorerie"), q, runs)
                 + _field(f"inst_{i}_rnd", _tr(lang, "payment rounding (decimal places)", "arrondi des paiements (décimales)"), q, 3) + _select(f"inst_{i}_rule", _tr(lang, "rule", "règle"), q, rules)
                 + _field(f"inst_{i}_fee", _tr(lang, "commitment fee on undrawn amount (annual, e.g. 0.005)", "commission d’engagement sur le montant non tiré (annuelle, p. ex. 0,005)"), q, 8)
                 + _select(f"inst_{i}_fdc", _tr(lang, "fee day count", "base de jours de la commission"), q, DCS)
                 + _field(f"inst_{i}_legal", _tr(lang, "legal term (KIND: words)", "modalité juridique (TYPE : mots)"), q, 30)
                 + _select(f"inst_{i}_lb", _tr(lang, "its basis", "sa base"), q, [("", "—"), ("SOURCE", _tr(lang, "a source", "une source")), ("ASSUMPTION", _tr(lang, "assumption", "hypothèse"))])
                 + _field(f"inst_{i}_lr", _tr(lang, "its source reference", "sa référence"), q, 20) + "</fieldset>")
    for j in (1, 2, 3):
        body += _field(f"tr_{j}_cdays", _tr(lang, f"Trigger T{j}: covenant cure period (days)", f"Déclencheur T{j} : délai de correction de la clause (jours)"), q, 4)
    sts = [("UNKNOWN", _tr(lang, "unknown (both)", "inconnu (les deux)")), ("TRUE", _tr(lang, "holds", "remplie")), ("FALSE", _tr(lang, "does not hold", "non remplie"))]
    for k in (1, 2):
        body += ("<div>" + _field(f"av_{k}_act", _tr(lang, f"Draw available only if (draw id {k})", f"Tirage disponible seulement si (identifiant {k})"), q, 8)
                 + _field(f"av_{k}_cond", _tr(lang, "condition (words)", "condition (mots)"), q, 24) + _select(f"av_{k}_state", _tr(lang, "condition", "condition"), q, sts) + "</div>")
    body += _field("unsup", _tr(lang, "Other stated terms not modelled (names, ';')", "Autres modalités indiquées non modélisées (noms, « ; »)"), q, 40)
    body += _field("conc", _tr(lang, "Maturity concentration threshold (share, e.g. 0.5)", "Seuil de concentration des échéances (part, p. ex. 0,5)"), q, 6)
    return body


T2 = {"en": {"ev": "What happens in each reading", "COVENANT_NOTICE": "Covenant notice", "CURED": "Cured", "ACCELERATION": "Acceleration", "MISSED_PAYMENT": "Missed payment", "DRAW_UNAVAILABLE": "Draw unavailable",
             "NOT_DETERMINED": "Not determined", "hyp": "hypothetical", "cons": "consequence of the terms", "obs": "in the plan as read", "int": "Interest and fees (exact)", "drawn": "Drawn and available",
             "row": "{a} to {b} ({d} days): principal {p} × rate {r} × {f} = {i}", "pay": "Due {d}: {a}", "payamt": "payment {x}", "nopay": "no finite decimal and no rounding rule stated: not added to any cash run",
             "fee": "Commitment fee on the undrawn amount", "unpaid": "Accrued and not yet due at {d}: {a}", "withint": "Plan plus the stated interest payments: first listed payment not paid: {x}.", "none": "none",
             "notadded": "Interest not added: {x}.", "cure": "Computed cure for {t}: breach on {b}, cash at {d}: {c} against minimum {m}: {s}.", "conc": "Maturity concentration", "concrow": "{w} ({c}): {a}, {s} of the listed payments{flag}",
             "flag": " — at or above the stated threshold", "legal": "Legal terms (recorded with their basis, not applied)", "uns": "Stated terms not modelled", "lim": "Limits",
             "cs": {"CURED": "cured", "NOT_CURED": "not cured", "UNKNOWN": "not decided: both read", "NO_BREACH_IN_PLAN_AS_ENTERED": "no breach in the plan as entered"},
             "basis": {"SOURCE": "source", "ASSUMPTION": "assumption"}, "change": "{d}: {k} {a} {x}", "avail": "available {x} from {d}", "start": "Principal at start {p}; available at start {a}."},
      "fr": {"ev": "Ce qui se passe dans chaque lecture", "COVENANT_NOTICE": "Avis de manquement à une clause", "CURED": "Corrigé", "ACCELERATION": "Exigibilité anticipée", "MISSED_PAYMENT": "Paiement manqué", "DRAW_UNAVAILABLE": "Tirage indisponible",
             "NOT_DETERMINED": "Non déterminé", "hyp": "hypothétique", "cons": "conséquence des modalités", "obs": "dans le plan tel que lu", "int": "Intérêts et frais (exacts)", "drawn": "Tiré et disponible",
             "row": "du {a} au {b} ({d} jours) : principal {p} × taux {r} × {f} = {i}", "pay": "Dû le {d} : {a}", "payamt": "paiement {x}", "nopay": "aucune décimale finie et aucune règle d’arrondi indiquée : non ajouté à un déroulé de trésorerie",
             "fee": "Commission d’engagement sur le montant non tiré", "unpaid": "Couru et non encore dû au {d} : {a}", "withint": "Plan avec les paiements d’intérêts indiqués : premier paiement listé non payé : {x}.", "none": "aucun",
             "notadded": "Intérêts non ajoutés : {x}.", "cure": "Correction calculée pour {t} : manquement le {b}, trésorerie au {d} : {c} pour un minimum de {m} : {s}.", "conc": "Concentration des échéances", "concrow": "{w} ({c}) : {a}, soit {s} des paiements listés{flag}",
             "flag": " — au seuil indiqué ou au-dessus", "legal": "Modalités juridiques (enregistrées avec leur base, non appliquées)", "uns": "Modalités indiquées non modélisées", "lim": "Limites",
             "cs": {"CURED": "corrigé", "NOT_CURED": "non corrigé", "UNKNOWN": "non tranché : les deux sont lus", "NO_BREACH_IN_PLAN_AS_ENTERED": "aucun manquement dans le plan tel que saisi"},
             "basis": {"SOURCE": "source", "ASSUMPTION": "hypothèse"}, "change": "{d} : {k} {a} {x}", "avail": "disponible {x} dès le {d}", "start": "Principal au départ {p} ; disponible au départ {a}."}}
# R03-52 xd (XD-GRACE-01, XD-SPLIT-03): why a trigger or a consequence is not determined, in words (no stored code on the page)
WHY2 = {"en": {"ALLOCATION_DEPENDENT": "the two tested rules leave it short, but a split of the eligible cash pays it with every earlier payment: which cash pays which payment decides it",
               "ALLOCATION_DEPENDENT_IN_GRACE": "short on its due date, but within the grace period a split of the eligible cash pays it: whether the trigger fires depends on which cash pays which payment",
               "ORDER_DEPENDENT": "depends on the order of same-day items", "ORDER_DEPENDENT_IN_GRACE": "within the grace period, whether it is paid depends on the order of same-day items",
               "MIN_CASH_BREACH_IN_SOME_SCENARIOS": "the minimum balance is breached in some tested scenarios only",
               "IN_GRACE": "within the grace period, whether it is paid is not decided from the stated inputs", "other": "not decided from the stated inputs",
               "corr_h": "Corrected in this version", "corr": "Reading #{n}: previously {a}; now {b}.", "none": "nothing",
               "na": "Trigger {t}: the stated term '{k}' ({v}) is not applied by this reading (for a notice requirement: the dates shown do not wait for any notice); every result here excludes it."},
        "fr": {"ALLOCATION_DEPENDENT": "les deux règles testées le laissent à court, mais une répartition de la trésorerie admissible le paie avec chaque paiement antérieur : c’est la trésorerie affectée à chaque paiement qui décide",
               "ALLOCATION_DEPENDENT_IN_GRACE": "à court à son échéance, mais dans le délai de grâce une répartition de la trésorerie admissible le paie : le déclenchement dépend de la trésorerie affectée à chaque paiement",
               "ORDER_DEPENDENT": "dépend de l’ordre des éléments du même jour", "ORDER_DEPENDENT_IN_GRACE": "dans le délai de grâce, son paiement dépend de l’ordre des éléments du même jour",
               "MIN_CASH_BREACH_IN_SOME_SCENARIOS": "le solde minimal n’est franchi que dans certains scénarios testés",
               "IN_GRACE": "dans le délai de grâce, son paiement n’est pas tranché à partir des données indiquées", "other": "non tranché à partir des données indiquées",
               "corr_h": "Corrigé dans cette version", "corr": "Lecture n° {n} : auparavant {a} ; maintenant {b}.", "none": "rien",
               "na": "Déclencheur {t} : la modalité indiquée « {k} » ({v}) n’est pas appliquée par cette lecture (pour une exigence d’avis : les dates indiquées n’attendent aucun avis) ; tous les résultats ici l’excluent."}}


def _why2(code, lang) -> str:
    L = WHY2["fr" if lang == "fr" else "en"]
    if code in L:
        return L[code]
    return L["IN_GRACE"] if str(code or "").endswith("_IN_GRACE") else L["other"]


def _ev_words(ev, L, lang) -> str:
    what = ev.get("instrument") or ev.get("obligation") or ev.get("action") or ""
    return f'{L[ev["class"]]} {what}'.strip()


_frtypo.fr_tables(T2)
_frtypo.fr_tables(WHY2)
LIMITS_FR = {"interest is computed on the plan's stated principal timeline; an acceleration does not recompute it": "les intérêts sont calculés sur le calendrier de principal indiqué dans le plan ; une exigibilité anticipée ne les recalcule pas",
             "legal terms are recorded with their basis and not applied to the cash arithmetic": "les modalités juridiques sont enregistrées avec leur base et ne sont pas appliquées au calcul de trésorerie",
             "counterfactual readings of stated terms only: not a legal interpretation, not a forecast; guarantees are never assumed": "lectures contrefactuelles des modalités indiquées seulement : ni interprétation juridique, ni prévision ; aucune garantie n’est supposée"}


def _numf(lang):
    """R03-50 wf (E): the page's own number format for an engine amount (exact string in, display string out)."""
    return lambda v: V.num(v, lang)


def html2(res: dict, lang: str) -> str:
    from v9.delta import fxsurface as FXS                                     # R03-49 wx: the plan's rates (or why the cash reading is withheld)
    L = T2["fr" if lang == "fr" else "en"]; out = [f'<section data-debt2="{e(res["basis"])}">' + FXS.html(res.get("fx"), lang) + f'<h3>{e(L["ev"])}</h3>']
    for ev in res["observed_missed_payments"]:
        out.append(f'<p data-debt-event="MISSED_PAYMENT" data-observed="1">{e(L["MISSED_PAYMENT"])}{e(_frtypo.colon(lang))} {e(ev["obligation"])} {e(ev.get("date") or "")} ({e(L["obs"])})</p>')
    for c in res["counterfactuals"]:
        li = []
        for ev in c["events"]:
            what = ev.get("instrument") or ev.get("obligation") or ev.get("action") or ""
            extra = " → ".join(ev["path"]) if ev.get("path") else (ev.get("trigger") or "")
            tag = [L["cons"]] if ev.get("consequence") else []
            tag += [L["hyp"]] if ev.get("hypothetical") else []
            why = (" — " + _why2(ev.get("why"), lang)) if ev["class"] == "NOT_DETERMINED" else ""          # R03-52 xd: the reason, in words
            li.append(f'<li data-debt-event="{e(ev["class"])}"' + (f' data-debt-why="{e(ev.get("why") or "")}"' if why else "") + f'>{e(L[ev["class"]])}{e(_frtypo.colon(lang))} {e(what)} {e(ev.get("date") or "")} {e(extra)}{e(why)}' + (f' ({e(", ".join(tag))})' if tag else "") + "</li>")
        out.append(f'<div data-debt2-cf="{c["n"]}"><p><strong>#{c["n"]}</strong> {e(", ".join(DT.choice_words(k, v, lang) for k, v in c["choices"].items()))}</p><ul class=c>{"".join(li)}</ul></div>')
    if res.get("corrections"):                                                # R03-52 xd: what this version reads differently, never silent
        WL = WHY2["fr" if lang == "fr" else "en"]
        out.append(f'<h3>{e(WL["corr_h"])}</h3><ul class=c data-debt-corrections="{len(res["corrections"])}">' + "".join(
            f'<li>{e(WL["corr"].format(n=c_["counterfactual"], a=", ".join(_ev_words(x, L, lang) for x in c_["r0351"]) or WL["none"], b=", ".join(_ev_words(x, L, lang) for x in c_["now"]) or WL["none"]))}</li>'
            for c_ in res["corrections"]) + "</ul>")
    out.append(DT.min_cash_html(res.get("min_cash_definition"), lang, esc=e, num=_numf(lang)))      # R03-51 xd (XD-DEBT-02)
    for cu in res["computed_cures"]:
        out.append(f'<p data-cure="{e(cu["state"])}">{e(L["cure"].format(t=cu["trigger"], b=cu.get("breach") or "—", d=cu.get("test_date") or "—", c=", ".join(_xnum(x, lang) for x in cu.get("cash_at_test") or []) or "—", m=_xnum(cu.get("minimum"), lang), s=L["cs"].get(cu["state"], cu["state"])))}</p>')
    if res["interest"]:
        out.append(f'<h3>{e(L["int"])}</h3>')
        for i, row in res["interest"].items():
            out.append(f'<h4>{e(i)}</h4>')
            dv = row.get("drawn_vs_available")
            if dv:
                ch = "; ".join(L["change"].format(d=x["date"], k=x["kind"], a=x["action"], x=_xnum(x["principal_change"], lang)) for x in dv["changes"])
                out.append(f'<p data-drawn="1">{e(L["drawn"])}{e(_frtypo.colon(lang))} {e(L["start"].format(p=_xnum(dv["principal_start"], lang), a=_xnum(dv["available_start"], lang)))} {e(ch)}</p>')
            for key, head in (("interest", None), ("commitment_fee", L["fee"])):
                blk = row.get(key)
                if not blk or blk.get("state") == "NOT_COMPUTED":
                    continue
                acc = blk.get("accrual") if key == "interest" else blk
                if acc is None:
                    out.append(f'<p class="una">{e(i)}: scenario-dependent</p>'); continue
                rows = "".join(f'<li>{e(L["row"].format(a=r_["from"], b=r_["to"], d=r_["days"], p=_xnum(r_["principal"], lang), r=_xnum(r_["rate"], lang), f=r_["year_fraction"], i=_xnum(r_["interest"], lang)))}</li>' for r_ in acc["rows"])
                pays = "".join(f'<li data-interest-pay="{e(p_["date"])}">{e(L["pay"].format(d=p_["date"], a=_xnum(p_["amount"], lang)))}'
                               + (f' — {e(L["payamt"].format(x=V.num(p_["payment_amount"], lang)))}' if p_.get("payment_amount") else (f' — {e(L["nopay"])}' if key == "interest" else "")) + "</li>" for p_ in acc["payments"])
                out.append((f"<p>{e(head)} ({e(acc['day_count'])})</p>" if head else f"<p>{e(acc['day_count'])}</p>") + f'<ul class=c data-accrual="{e(key)}">{rows}</ul><ul class=c>{pays}</ul>'
                           + f'<p>{e(L["unpaid"].format(d=acc["end"], a=_xnum(acc["accrued_unpaid_at_end"], lang)))}</p>')
    if res.get("with_interest"):
        f_ = res["with_interest"]["first_shortfall"]
        u_ = (res.get("first_unpaid") or {}).get("with_interest") if f_ else None                    # R03-50 wf (E): the unpaid amount beside the payment
        wx = (res.get("allocation_exact") or {}).get("with_interest")
        if wx is not None and f_:                                                 # R03-52 xd (XD-SPLIT-04): allocation-aware, as on the plan page
            f_, u_ = wx["first_shortfall"], wx["first_shortfall_unpaid"]
        sp = f_ is not None and f_.get("state") == DT.ALLOCATION_DEPENDENT
        out.append(f'<p data-with-interest="{e((f_ or {}).get("obligation") or "")}" data-with-interest-unpaid="{e((u_ or {}).get("unpaid") or "")}">{e(L["withint"].format(x=(f_["obligation"] + " (" + f_["date"] + (", " + _why2(DT.ALLOCATION_DEPENDENT, lang) if sp else (", " + DT.unpaid_text(u_, lang, _numf(lang)) if u_ else "")) + ")") if f_ else L["none"]))}</p>'
                   + (f'<p data-with-interest-detail="1">{e(DT.unpaid_detail_text(u_, lang, _numf(lang)))}</p>' if DT.unpaid_detail_text(u_, lang, _numf(lang)) else ""))
    if res.get("interest_not_added"):
        na = ", ".join(str(x.get("instrument")) + " " + str(x.get("date") or "—") for x in res["interest_not_added"])
        out.append(f'<p class="una">{e(L["notadded"].format(x=na))}</p>')
    conc = res["concentration"]["plan"]
    if conc:
        out.append(f'<h3>{e(L["conc"])}</h3><ul class=c>' + "".join(f'<li data-concentrated="{1 if b["concentrated"] else 0}">{e(L["concrow"].format(w=b["window"], c=b["currency"], a=_xnum(b["amount"], lang), s=_pct(b["share"], lang), flag=L["flag"] if b["concentrated"] else ""))}</li>' for b in conc) + "</ul>")
    if res["legal_terms"]:
        out.append(f'<h3>{e(L["legal"])}</h3><ul class=c>' + "".join(f'<li data-legal="{e(x["kind"])}">{e(x["instrument"])} {e(x["kind"])}{e(_frtypo.colon(lang))} {e(x["text"])} ({e(L["basis"][x["basis"]])}{(" " + e(x["ref"])) if x.get("ref") else ""})</li>' for x in res["legal_terms"]) + "</ul>")
    if res["unsupported_terms"] or res.get("terms_not_applied"):
        WL = WHY2["fr" if lang == "fr" else "en"]
        out.append(f'<h3>{e(L["uns"])}</h3><ul class=c>' + "".join(f'<li data-unsupported="1">{e(x["term"])}{e(_frtypo.colon(lang))} {e(_unsup_text(x, lang))}</li>' for x in res["unsupported_terms"])
                   + "".join(f'<li data-not-applied="{e(x["term"])}">{e(WL["na"].format(t=x["trigger"], k=x["term"], v=json.dumps(x["value"], ensure_ascii=False, sort_keys=True)))}</li>' for x in res.get("terms_not_applied") or []) + "</ul>")
    out.append(f'<h3>{e(L["lim"])}</h3><ul class=c>' + "".join(f"<li>{e(LIMITS_FR.get(x, x) if lang == 'fr' else x)}</li>" for x in res["limits"]) + "</ul>")
    return "".join(out) + "</section>"


def _unsup_text(x, lang):
    if lang != "fr":
        return x["explanation"]
    return _frtypo.fr("non modélisé : aucun montant, aucune date ni aucun état n’en est tiré ; tous les résultats ici l’excluent") if x.get("known_as") else _frtypo.fr("modalité non reconnue par cette version : nommée et conservée, jamais interprétée ; tous les résultats ici l’excluent")


def _save_form(lang, path, pid, plan_rec, q, keys, pv) -> str:
    hidden = "".join(V.hid(k, V.q1(q, k)) for k in keys if V.q1(q, k))
    tgt = pv["target"]
    return (f'<form method="post" action="{e(K.href(path, lang, {}))}" data-fterms-save="1">' + V.hid("csrf", "{CSRF}") + V.hid("pid", pid) + V.hid("plan", plan_rec["id"]) + V.hid("rev", str(plan_rec["revision"]))
            + V.hid("trev", str(tgt["revision"]) if tgt else "") + V.hid("token", pv["token"]) + hidden + f'<button>{e(w_("save", lang))}</button></form>')


def _saved_banner(desk, lang, rec, plan_rec) -> str:
    if rec is None:
        return ""
    st_ = FTM.staleness(desk, rec); rp = FTM.replay(desk, rec)
    txt = _tr(lang, f'Saved terms {rec["id"]} (revision {rec["revision"]}) on plan version {rec["body"]["plan"]["rev"]}; recomputed from that version: {"reproduced" if rp["state"] == "REPRODUCED" else "NOT reproduced"}.',
              f'Modalités enregistrées {rec["id"]} (révision {rec["revision"]}) sur la version {rec["body"]["plan"]["rev"]} du plan ; recalculées depuis cette version : {"reproduites" if rp["state"] == "REPRODUCED" else "NON reproduites"}.')
    if st_:
        txt += " " + _tr(lang, f'The plan now has version {st_["latest"]}: the form below shows the saved terms read on that version; save them again to pin them to it.',
                         f'Le plan a maintenant la version {st_["latest"]} : le formulaire ci-dessous montre les modalités enregistrées lues sur cette version ; enregistrez-les de nouveau pour les y rattacher.')
    return f'<p class="flash" role="status" data-fterms-saved="{e(rec["id"])}" data-fterms-replay="{e(rp["state"])}" data-fterms-stale="{1 if st_ else 0}">{e(txt)}</p>'


def v_debt2(desk, lang, q, csrf, flash=None):
    """R03-49 wd: the debt page with /2 fields and a saved form. Every R03-48 reading is shown exactly as before."""
    from v9.delta import funding_view as FV
    rec, pid, plan_id, r_, out = _head(desk, lang, q, "/project/funding/debt", "debt")
    if r_ is not None:
        plan = F.plan_body(r_); saved = FTM.saved_for(desk, plan_id)
        if saved is not None and saved["body"].get("debt") and not V.q1(q, "go"):
            q = dict(q, **query_from_debt(saved["body"]["debt"]))
        out.append(_saved_banner(desk, lang, saved, r_))
        out.append(_debt_form_v2(lang, pid, plan_id, plan, q))
        if V.q1(q, "go"):
            try:
                terms = debt_terms2_from_query(q, plan) if _pfx(q) else debt_terms_from_query(q, plan)
                from v9.delta import fxsurface as FXS
                if FXS.withheld(FXS.context(plan)):                          # R03-49 wx: no cash reading over a plan with an unusable rate
                    out.append(html2(FTM.run(plan, terms), lang) if terms["schema"] == FTM.SCHEMA2 else FXS.html(FXS.context(plan), lang))
                elif terms["schema"] == FTM.SCHEMA2:
                    res2 = FTM.run(plan, terms); base_res = F.run(plan)
                    t1, _m, _c = FTM._to_v1(terms, plan, base_res); p2, _r, _a = FTM._with_interest(plan, terms, res2["interest"])
                    out.append(DT.html(DT.run(p2 if p2 is not None else plan, t1), lang, esc=e, num=_numf(lang))); out.append(html2(res2, lang))
                    out.append(_risk_html(p2 if p2 is not None else plan, t1, lang, pid, plan_id))
                    dil = (saved or {}).get("body", {}).get("dilution") if saved else None
                    pv = FTM.preview(desk, r_, terms, dil)
                    out.append(_save_form(lang, "/project/funding/debt/save", pid, r_, q, ("pid", "plan", "go", "pfx") + STATE_KEYS["/project/funding/debt"][3:], pv).replace("{CSRF}", K.esc_exact(csrf)))
                else:
                    out.append(FXS.html(FXS.context(plan), lang))
                    out.append(DT.html(DT.run(plan, terms), lang, esc=e, num=_numf(lang))); out.append(_risk_html(plan, terms, lang, pid, plan_id))
            except DeltaRefusal as exc:
                out.append(_refusal_html(exc, lang))
    return FV.shell(lang, w_("debt", lang), "".join(out) + _foot(lang, pid, plan_id), q, flash=flash)


def _debt_form_v2(lang, pid, plan_id, plan, q):
    f = _debt_form(lang, pid, plan_id, plan, q)
    btn = f'<button>{e(w_("run", lang))}</button></form>'
    assert f.endswith(btn)
    return f[: -len(btn)] + _debt2_form_fields(lang, plan, q) + btn


# ---------------------------------------------------------------- dilution page
def dilution_from_query(q, plan) -> dict:
    g = lambda k: V.q1(q, k).strip()  # noqa: E731
    c = "DILUTION_INPUT"; ins = []
    for i in (1, 2, 3):
        k = g(f"d_{i}_kind")
        if not k:
            continue
        x = {"kind": k, "id": g(f"d_{i}_id") or f"I{i}"}
        num = lambda f_, what: _num_in(g(f"d_{i}_{f_}"), what, c) if g(f"d_{i}_{f_}") else None  # noqa: E731
        if k == "WARRANT":
            x.update(warrants=num("w", "warrants"), shares_per_warrant=num("k", "shares per warrant"), strike=num("x", "strike"), expiry=g(f"d_{i}_exp"), exercise_date=g(f"d_{i}_on"), method=g(f"d_{i}_meth") or "BOTH")
            if g(f"d_{i}_part"):                                               # R03-51 xd (XD-WARR-04/05): /2 warrant terms
                x["exercised_warrants"] = num("part", "warrants exercised")
            if g(f"d_{i}_from"):
                x["exercisable_from"] = g(f"d_{i}_from")
        else:
            x.update(principal=num("prin", "principal"), discount=num("disc", "discount") or "0", floor_price=num("flo", "floor price"), cap_price=num("cap", "cap price"))
            if g(f"d_{i}_on"):
                x["conversion_date"] = g(f"d_{i}_on")
        if g(f"d_{i}_frule"):
            x["fraction_policy"] = {"rule": g(f"d_{i}_frule")} | ({"reference_price": num("fprice", "cash-in-lieu price")} if g(f"d_{i}_fprice") else {})
        if g(f"d_{i}_lim"):
            x["share_limit"] = {"max_shares": num("lim", "share limit")}
        if g(f"d_{i}_red"):
            x["redemption"] = {"state": g(f"d_{i}_red")} | ({"price_per_warrant" if k == "WARRANT" else "premium": num("redp", "redemption")} if g(f"d_{i}_redp") else {})
        ins.append(x)
    t = {"schema": WR.DTERMS_SCHEMA2 if any(x.get(f_) for x in ins for f_ in WR.FIELDS2) else WR.DTERMS_SCHEMA, "basis": g("basis") or "ASSUMPTION", "instruments": ins,
         "prices": [_num_in(p, "share price", c) for p in g("prices").split(";") if p.strip()]}
    if g("ref"):
        t["ref"] = g("ref")
    if g("shares"):
        t["opening_shares"] = _num_in(g("shares"), "shares before", c)
    if g("cashb"):
        t["cash_before"] = _num_in(g("cashb"), "cash before", c)
    return t


def query_from_dilution(t: dict) -> dict:
    q = {"go": "1", "basis": t.get("basis") or "ASSUMPTION", "ref": t.get("ref") or "", "shares": t.get("opening_shares") or "", "cashb": t.get("cash_before") or "", "prices": "; ".join(t.get("prices") or [])}
    for i, x in enumerate((t.get("instruments") or [])[:3], 1):
        q[f"d_{i}_kind"] = x["kind"]; q[f"d_{i}_id"] = x["id"]
        for f_, k in (("w", "warrants"), ("k", "shares_per_warrant"), ("x", "strike"), ("exp", "expiry"), ("on", "exercise_date"), ("meth", "method"), ("prin", "principal"), ("disc", "discount"), ("flo", "floor_price"), ("cap", "cap_price"),
                       ("part", "exercised_warrants"), ("from", "exercisable_from")):
            if x.get(k) not in (None, ""):
                q[f"d_{i}_{f_}"] = str(x[k])
        if x.get("conversion_date"):
            q[f"d_{i}_on"] = x["conversion_date"]
        if x.get("fraction_policy"):
            q[f"d_{i}_frule"] = x["fraction_policy"]["rule"]; q[f"d_{i}_fprice"] = str(x["fraction_policy"].get("reference_price") or "")
        if x.get("share_limit"):
            q[f"d_{i}_lim"] = str(x["share_limit"]["max_shares"])
        if x.get("redemption"):
            q[f"d_{i}_red"] = x["redemption"]["state"]; q[f"d_{i}_redp"] = str(x["redemption"].get("price_per_warrant") or x["redemption"].get("premium") or "")
    return {k: [v] for k, v in q.items()}


def _dil_form(lang, pid, plan_id, plan, q):
    body = V.hid("pid", pid) + V.hid("plan", plan_id) + V.hid("go", "1")
    body += _select("basis", _tr(lang, "Basis", "Base"), q, [("ASSUMPTION", _tr(lang, "assumption", "hypothèse")), ("SOURCE", _tr(lang, "a source", "une source"))]) + _field("ref", _tr(lang, "Source reference", "Référence de la source"), q, 30)
    body += "<div>" + _field("shares", _tr(lang, "Shares before (single shares; blank: from the plan)", "Actions avant (unités ; vide : celles du plan)"), q, 14) + _field("cashb", _tr(lang, "Cash before (currency units; blank: the plan's cash on the date)", "Trésorerie avant (unités monétaires ; vide : celle du plan à la date)"), q, 12) + "</div>"
    body += _field("prices", _tr(lang, "Share prices to read at (scenarios, ';')", "Cours auxquels lire (scénarios, « ; »)"), q, 30)
    kinds = [("", "—"), ("WARRANT", _tr(lang, "warrants", "bons de souscription")), ("VARIABLE_CONVERSION", _tr(lang, "variable-price conversion", "conversion à prix variable"))]
    meths = [("BOTH", _tr(lang, "cash and cashless, side by side", "en espèces et sans décaissement, côte à côte")), ("CASH", _tr(lang, "cash", "en espèces")), ("CASHLESS", _tr(lang, "cashless (net shares)", "sans décaissement (actions nettes)"))]
    fr_ = [("", _tr(lang, "none stated", "aucune indiquée")), ("FLOOR", _tr(lang, "round down", "arrondi inférieur")), ("CASH_IN_LIEU", _tr(lang, "cash in lieu", "espèces en remplacement"))]
    reds = [("", _tr(lang, "none stated", "aucun indiqué")), ("FALSE", _tr(lang, "not redeemed", "non racheté")), ("TRUE", _tr(lang, "redeemed", "racheté")), ("UNKNOWN", _tr(lang, "unknown (both)", "inconnu (les deux)"))]
    for i in (1, 2, 3):
        body += (f"<fieldset><legend>{e(_tr(lang, f'Instrument {i}', f'Instrument {i}'))}</legend>" + _select(f"d_{i}_kind", _tr(lang, "kind", "type"), q, kinds) + _field(f"d_{i}_id", _tr(lang, "name", "nom"), q, 6)
                 + _field(f"d_{i}_w", _tr(lang, "warrants", "bons"), q, 8) + _field(f"d_{i}_k", _tr(lang, "shares per warrant", "actions par bon"), q, 4) + _field(f"d_{i}_x", _tr(lang, "strike", "prix d’exercice"), q, 6)
                 + _field(f"d_{i}_exp", _tr(lang, "expiry", "échéance"), q, 10) + _field(f"d_{i}_on", _tr(lang, "exercise / conversion date", "date d’exercice ou de conversion"), q, 10) + _select(f"d_{i}_meth", _tr(lang, "exercise", "exercice"), q, meths)
                 + _field(f"d_{i}_from", _tr(lang, "exercisable from (blank: any day up to expiry)", "exerçable à partir du (vide : tout jour jusqu’à l’échéance)"), q, 10)
                 + _field(f"d_{i}_part", _tr(lang, "warrants exercised (blank: all)", "bons exercés (vide : tous)"), q, 8)
                 + "<br>" + _field(f"d_{i}_prin", _tr(lang, "principal", "principal"), q, 8) + _field(f"d_{i}_disc", _tr(lang, "discount (e.g. 0.2)", "décote (p. ex. 0,2)"), q, 5) + _field(f"d_{i}_flo", _tr(lang, "floor price", "prix plancher"), q, 6)
                 + _field(f"d_{i}_cap", _tr(lang, "cap price", "prix plafond"), q, 6) + "<br>" + _select(f"d_{i}_frule", _tr(lang, "fractions", "fractions"), q, fr_) + _field(f"d_{i}_fprice", _tr(lang, "cash-in-lieu price", "prix des espèces en remplacement"), q, 6)
                 + _field(f"d_{i}_lim", _tr(lang, "share limit (most shares issuable)", "limite d’actions (nombre maximal émis)"), q, 8) + _select(f"d_{i}_red", _tr(lang, "redemption", "rachat"), q, reds)
                 + _field(f"d_{i}_redp", _tr(lang, "redemption price per warrant, or premium on principal", "prix de rachat par bon, ou prime sur le principal"), q, 6) + "</fieldset>")
    return V.fm("/project/funding/dilution", lang, body, "", button=w_("run", lang), method="prg")   # R03-52 xj (XJ-PRG-01)


D2 = {"en": {"tab": "Rows at each stated price", "agg": "Totals at each stated price (with the stated redemption; an unknown redemption leaves the total open)", "pot": "Potential new shares (never counted as issued)", "rec": "Reconciliation",
             "row": "{i} at {p}, {m}: {st}", "new": "{n} new shares: {a} of the {b} before, {c} of the {af} after; existing holders keep {r}.", "cash": "Cash before {cb}, in {ci}, out {co}, after {ca}.",
             "cps": "Cash per share {x} → {y}.", "nd": "share count NOT DETERMINED (never counted as 0): {why}", "lim": "share limit: {x} shares above the limit are not issued", "unc": "; principal not converted stays outstanding: {x}",
             "agg_row": "At {p}, warrants {m}: {n} new shares in total", "agg_nd": "At {p}, warrants {m}: total NOT DETERMINED ({x} blocked)", "agg_bounds": "At {p}, warrants {m}: total NOT DETERMINED, between {lo} and {hi} new shares: whether {x} is redeemed is not stated",
             "agg_fixed": " ({i} read as {mm}, its only stated method)", "corr_h": "Corrected in this version", "corr": "{what} at {p}: previously {a}, now {b}.", "corr_agg": "Total", "corr_row": "Row {i}",
             "nd_word": "not determined", "potrow": "{i}: at most {x} new shares ({s})", "unb": "{i}: no maximum (no floor and no share limit stated)",
             "cmp": "Worked comparison: cash against cashless exercise", "cmprow": "At {p}: cash {a} new shares and {ca} received; cashless {b} new shares and nothing received.",
             "CONVERSION": "conversion", "REDEEMED": "redeemed (cash paid instead of shares)", "LIMITED": "issued up to the share limit",
             "st": {"BOUNDED": "bounded by the warrant terms", "BOUNDED_BY_FLOOR": "bounded by the floor price", "BOUNDED_BY_SHARE_LIMIT": "bounded by the share limit", "UNBOUNDED": "unbounded"},
             "src": {"STATED": "stated", "FROM_PLAN": "from the plan", "SCENARIO_DEPENDENT": "differs between the plan's tested scenarios", "NOT_STATED": "not stated",
                     "FX_NOT_CONVERTED": "not determined: an item in another currency has no usable rate (never counted as zero)"},
             "cash_nd": "Cash before {why}; no cash after and no cash per share are stated.",
             "aggc": "At {p}, warrants {m}: received {ci}, paid {co}, net {nc}; cash {cb} before and {ca} after; {sa} shares after ({sb} before + {n} new): {cps} per diluted share ({ca} ÷ {sa}){pb}; {cur}.",
             "aggc_pb": ", against {x} before", "aggc_nd": "At {p}, warrants {m}: no cash per diluted share: {why}.", "aggc_gross": "At {p}, warrants {m}: received {ci}, paid {co}, net {nc}; {sa} shares after ({sb} before + {n} new); no cash per diluted share: {why}.",
             "cur_plan": "currency {c} (the plan's; the terms state no currency for a strike)", "cur_none": "currency not stated",
             "aggc_h": "Issuer cash and cash per diluted share at each stated price (every instrument of the total)",
             "why": {"SHARE_COUNT_NOT_DETERMINED": "the share count is not determined", "NO_COMMON_CASH_BEFORE": "the instruments are read at different exercise dates, so they have no common cash before",
                     "CASH_BEFORE_NOT_DETERMINED": "the cash before is not determined", "ZERO_DENOMINATOR": "there are no shares after (zero denominator)"}},
      "fr": {"tab": "Lignes à chaque cours indiqué", "agg": "Totaux à chaque cours indiqué (avec le rachat indiqué ; un rachat inconnu laisse le total ouvert)", "pot": "Actions nouvelles potentielles (jamais comptées comme émises)", "rec": "Rapprochement",
             "row": "{i} à {p}, {m} : {st}", "new": "{n} actions nouvelles : {a} des {b} actions avant, {c} des {af} actions après ; les porteurs actuels gardent {r}.", "cash": "Trésorerie avant {cb}, entrées {ci}, sorties {co}, après {ca}.",
             "cps": "Trésorerie par action {x} → {y}.", "nd": "nombre d’actions NON DÉTERMINÉ (jamais compté comme 0) : {why}", "lim": "limite d’actions : {x} actions au-delà de la limite ne sont pas émises", "unc": " ; le principal non converti reste dû : {x}",
             "agg_row": "À {p}, bons {m} : {n} actions nouvelles au total", "agg_nd": "À {p}, bons {m} : total NON DÉTERMINÉ ({x} bloqué)", "agg_bounds": "À {p}, bons {m} : total NON DÉTERMINÉ, entre {lo} et {hi} actions nouvelles : le rachat de {x} n’est pas indiqué",
             "agg_fixed": " ({i} lu en {mm}, sa seule méthode indiquée)", "corr_h": "Corrigé dans cette version", "corr": "{what} à {p} : auparavant {a}, maintenant {b}.", "corr_agg": "Total", "corr_row": "Ligne {i}",
             "nd_word": "non déterminé", "potrow": "{i} : au plus {x} actions nouvelles ({s})", "unb": "{i} : aucun maximum (ni plancher ni limite d’actions indiqués)",
             "cmp": "Comparaison détaillée : exercice en espèces et sans décaissement", "cmprow": "À {p} : en espèces {a} actions nouvelles et {ca} reçus ; sans décaissement {b} actions nouvelles et rien de reçu.",
             "CONVERSION": "conversion", "REDEEMED": "racheté (espèces payées au lieu d’actions)", "LIMITED": "émis jusqu’à la limite d’actions",
             "st": {"BOUNDED": "borné par les modalités des bons", "BOUNDED_BY_FLOOR": "borné par le prix plancher", "BOUNDED_BY_SHARE_LIMIT": "borné par la limite d’actions", "UNBOUNDED": "non borné"},
             "src": {"STATED": "indiqué", "FROM_PLAN": "tiré du plan", "SCENARIO_DEPENDENT": "diffère entre les scénarios testés du plan", "NOT_STATED": "non indiqué",
                     "FX_NOT_CONVERTED": "non déterminée : un élément dans une autre devise n’a pas de taux utilisable (jamais comptée comme zéro)"},
             "cash_nd": "Trésorerie avant {why} ; aucune trésorerie après ni aucune trésorerie par action n’est indiquée.",
             "aggc": "À {p}, bons {m} : reçu {ci}, payé {co}, net {nc} ; trésorerie {cb} avant et {ca} après ; {sa} actions après ({sb} avant + {n} nouvelles) : {cps} par action diluée ({ca} ÷ {sa}){pb} ; {cur}.",
             "aggc_pb": ", contre {x} avant", "aggc_nd": "À {p}, bons {m} : aucune trésorerie par action diluée : {why}.", "aggc_gross": "À {p}, bons {m} : reçu {ci}, payé {co}, net {nc} ; {sa} actions après ({sb} avant + {n} nouvelles) ; aucune trésorerie par action diluée : {why}.",
             "cur_plan": "devise {c} (celle du plan ; les modalités n’indiquent aucune devise pour un prix d’exercice)", "cur_none": "devise non indiquée",
             "aggc_h": "Trésorerie de l’émetteur et trésorerie par action diluée à chaque cours indiqué (tous les instruments du total)",
             "why": {"SHARE_COUNT_NOT_DETERMINED": "le nombre d’actions n’est pas déterminé", "NO_COMMON_CASH_BEFORE": "les instruments sont lus à des dates d’exercice différentes : ils n’ont pas de trésorerie avant commune",
                     "CASH_BEFORE_NOT_DETERMINED": "la trésorerie avant n’est pas déterminée", "ZERO_DENOMINATOR": "il n’y a aucune action après (dénominateur nul)"}}}
_frtypo.fr_tables(D2)


def dil_html(res: dict, lang: str) -> str:
    from v9.delta import fxsurface as FXS                                     # R03-49 wx: the rates behind the plan cash
    L = D2["fr" if lang == "fr" else "en"]; WL = WR.T["fr" if lang == "fr" else "en"]; out = [f'<section data-dilution2="{e(res["basis"])}">' + FXS.html(res.get("fx"), lang) + f'<h3>{e(L["tab"])}</h3><ul class=c>']
    for r_ in res["rows"]:
        st_ = L.get(r_["state"]) if r_["state"] in ("REDEEMED", "LIMITED") else WL.get(r_["state"], r_["state"])
        m = WL.get(r_["method"]) or L.get(r_["method"]) or ""
        line = L["row"].format(i=r_["instrument"], p=V.num(r_["price"], lang), m=m, st=st_)
        rec, dn = r_["reconciliation"], r_["denominators"]
        if r_["new_shares"] is None:
            line += ". " + L["nd"].format(why=_blocked_words(r_.get("blocked_by") or r_["state"], lang))      # R03-49 lead (R0349-WJ-R2): words, not the stored code
        else:
            if dn["new"] not in (None, "0"):
                line += ". " + L["new"].format(n=_xnum(dn["new"], lang), a=_pct(dn["new_vs_before"], lang), b=_xnum(dn["before"], lang), c=_pct(dn["new_vs_after"], lang), af=_xnum(dn["after"], lang), r=_pct(dn["retained"], lang))
            if r_.get("excess_over_limit"):
                line += " " + L["lim"].format(x=_xnum(r_["excess_over_limit"], lang)) + (L["unc"].format(x=_xnum(r_["unconverted_principal"], lang)) if r_.get("unconverted_principal") else "")
            if rec["cash_before"] is None and rec.get("cash_before_source") in ("FX_NOT_CONVERTED", "SCENARIO_DEPENDENT"):   # R03-49 wx: why, in words
                line += " " + L["cash_nd"].format(why=L["src"][rec["cash_before_source"]])
            else:
                line += " " + L["cash"].format(cb=_xnum(rec["cash_before"], lang), ci=_xnum(rec["cash_in"], lang), co=_xnum(rec["cash_out"], lang), ca=_xnum(rec["cash_after"], lang))
            if rec.get("cash_per_share_after"):
                line += " " + L["cps"].format(x=_xnum(rec["cash_per_share_before"], lang), y=_xnum(rec["cash_per_share_after"], lang))
        out.append(f'<li data-dil-row="{e(r_["instrument"])}" data-dil-state="{e(r_["state"])}" data-dil-new="{e(r_["new_shares"] if r_["new_shares"] is not None else "NOT_DETERMINED")}">{e(line)}</li>')
    out.append(f'</ul><h3>{e(L["agg"])}</h3><ul class=c>')
    for a in res["aggregate"]:
        m = WL.get(a["warrant_method"]) or "—"
        txt = L["agg_row"].format(p=V.num(a["price"], lang), m=m, n=_xnum(a["new_shares"], lang)) if a["state"] == "DETERMINED" else L["agg_nd"].format(p=V.num(a["price"], lang), m=m, x=", ".join(a["blocked"]))
        if a.get("bounds"):                                                   # R03-51 xd (XD-WARR-02): an unknown redemption, with its bounds
            txt = L["agg_bounds"].format(p=V.num(a["price"], lang), m=m, lo=_xnum(a["bounds"]["low"], lang), hi=_xnum(a["bounds"]["high"], lang), x=", ".join(a["blocked"]))
        txt += "".join(L["agg_fixed"].format(i=i_, mm=WL.get(mm_, mm_)) for i_, mm_ in sorted((a.get("instrument_methods") or {}).items()) if mm_ != a["warrant_method"])
        out.append(f'<li data-dil-total="{e(a["new_shares"] if a["new_shares"] is not None else "NOT_DETERMINED")}">{e(txt)}</li>')
    if res.get("aggregate_cash"):                                             # R03-52 xd (XD-DIL-CASH-01): issuer cash and cash per diluted share
        out.append(f'</ul><h3>{e(L["aggc_h"])}</h3><ul class=c data-dil-cash="{len(res["aggregate_cash"])}">')
        for a in res["aggregate_cash"]:
            m = WL.get(a["warrant_method"]) or L.get("CONVERSION")
            cur = L["cur_plan"].format(c=a["currency"]["code"]) if a["currency"]["code"] else L["cur_none"]
            if a["cash_per_diluted_share"] is not None:
                txt = L["aggc"].format(p=V.num(a["price"], lang), m=m, ci=_xnum(a["gross_cash_in"], lang), co=_xnum(a["cash_out"], lang), nc=_xnum(a["net_cash"], lang), cb=_xnum(a["cash_before"], lang),
                                       ca=_xnum(a["cash_after"], lang), sa=_xnum(a["shares_after"], lang), sb=_xnum(a["shares_before"], lang), n=_xnum(a["new_shares"], lang), cps=_xnum(a["cash_per_diluted_share"], lang),
                                       pb=L["aggc_pb"].format(x=_xnum(a["cash_per_share_before"], lang)) if a["cash_per_share_before"] is not None else "", cur=cur)
            elif a["gross_cash_in"] is not None:
                txt = L["aggc_gross"].format(p=V.num(a["price"], lang), m=m, ci=_xnum(a["gross_cash_in"], lang), co=_xnum(a["cash_out"], lang), nc=_xnum(a["net_cash"], lang), sa=_xnum(a["shares_after"], lang),
                                             sb=_xnum(a["shares_before"], lang), n=_xnum(a["new_shares"], lang), why=L["why"][a["why"]])
            else:
                txt = L["aggc_nd"].format(p=V.num(a["price"], lang), m=m, why=L["why"][a["why"]])
            out.append(f'<li data-dil-cps="{e(a["cash_per_diluted_share"] or "NOT_DETERMINED")}" data-dil-cps-why="{e(a["why"] or "")}">{e(txt)}</li>')
    if res.get("corrections"):                                                # R03-51 xd: what this version reads differently, never silent
        out.append(f'</ul><h3>{e(L["corr_h"])}</h3><ul class=c data-dil-corrections="{len(res["corrections"])}">')
        for c_ in res["corrections"]:
            wv = lambda v: L["nd_word"] if v == "NOT_DETERMINED" else _xnum(v, lang)  # noqa: E731
            out.append(f'<li>{e(L["corr"].format(what=L["corr_agg"] if c_["what"] == "aggregate" else L["corr_row"].format(i=c_.get("instrument")), p=V.num(c_["price"], lang), a=wv(c_["r0350"]), b=wv(c_["now"])))}</li>')
    out.append(f'</ul><h3>{e(L["pot"])}</h3><ul class=c>')
    for i, p_ in res["potential"].items():
        out.append(f'<li data-dil-potential="{e(p_["state"])}">{e(L["potrow"].format(i=i, x=_xnum(p_["maximum_new_shares"], lang), s=L["st"][p_["state"]]) if p_["maximum_new_shares"] is not None else L["unb"].format(i=i))}</li>')
    out.append("</ul>")
    cash = {(r_["instrument"], r_["price"]): r_ for r_ in res["rows"] if r_["method"] == "CASH" and r_["redemption"] == "NOT_REDEEMED"}
    less = {(r_["instrument"], r_["price"]): r_ for r_ in res["rows"] if r_["method"] == "CASHLESS" and r_["redemption"] == "NOT_REDEEMED"}
    pairs = [(k, cash[k], less[k]) for k in cash if k in less and cash[k]["state"] == "EXERCISED"]
    if pairs:
        out.append(f'<h3>{e(L["cmp"])}</h3><ul class=c>' + "".join(f'<li data-dil-compare="{e(k[0])}">{e(k[0])}{e(_frtypo.colon(lang))} {e(L["cmprow"].format(p=V.num(k[1], lang), a=_xnum(a_["new_shares"], lang), ca=_xnum(a_["reconciliation"]["cash_in"], lang), b=_xnum(b_["new_shares"], lang)))}</li>' for k, a_, b_ in pairs) + "</ul>")
    return "".join(out) + "</section>"


_BLOCKED = {"FRACTION_POLICY": ("no rule for a fraction of a share is stated", "aucune règle pour une fraction d’action n’est indiquée"),
            "CASH_IN_LIEU_IN_CASH_EXERCISE": ("cash in lieu of a fraction in a cash exercise has no single meaning (the fraction at the price, or at the price less the strike): state which",
                                              "l’espèce versée au lieu d’une fraction dans un exercice en espèces n’a pas de sens unique (la fraction au cours, ou au cours moins le prix d’exercice) : indiquez lequel"),
            "CASH_IN_LIEU_PRICE": ("no price for cash in lieu of a fraction is stated", "aucun prix pour l’espèce versée au lieu d’une fraction n’est indiqué"),
            "UNRESOLVED": ("not resolved from the stated terms", "non résolu à partir des modalités indiquées")}


def _blocked_words(code, lang) -> str:
    return _BLOCKED[code][lang == "fr"] if code in _BLOCKED else str(code).replace("_", " ").lower()


def v_dilution(desk, lang, q, csrf, flash=None):
    from v9.delta import funding_view as FV
    rec, pid, plan_id, r_, out = _head(desk, lang, q, "/project/funding/dilution", "dilution")
    if r_ is not None:
        plan = F.plan_body(r_); saved = FTM.saved_for(desk, plan_id)
        if saved is not None and saved["body"].get("dilution") and not V.q1(q, "go"):
            q = dict(q, **query_from_dilution(saved["body"]["dilution"]))
        out.append(_saved_banner(desk, lang, saved, r_))
        out.append(_dil_form(lang, pid, plan_id, plan, q))
        if V.q1(q, "go"):
            try:
                t = dilution_from_query(q, plan); out.append(dil_html(WR.reading(t, plan), lang))
                debt = (saved or {}).get("body", {}).get("debt") if saved else None
                pv = FTM.preview(desk, r_, debt, t)
                out.append(_save_form(lang, "/project/funding/dilution/save", pid, r_, q, DIL_KEYS, pv).replace("{CSRF}", K.esc_exact(csrf)))
            except DeltaRefusal as exc:
                out.append(_refusal_html(exc, lang))
    return FV.shell(lang, w_("dilution", lang), "".join(out) + _foot(lang, pid, plan_id), q, flash=flash)


def post(desk, path, form, lang, csrf):
    """POST /project/funding/debt/save and /project/funding/dilution/save: the confirmation. Refused -> the page again (409) with the form kept."""
    st = R.ResearchStore(desk.root); q = {k: [v] for k, v in form.items() if k not in ("csrf", "token", "rev", "trev")}
    view = v_debt2 if path == "/project/funding/debt/save" else v_dilution
    try:
        from v9.delta import rproject as P
        prj = P.get(desk, form["pid"]); pid = prj["id"]
        plan_rec = st.get(form["plan"], int(form["rev"]))
        if plan_rec.get("kind") != "FUNDING_PLAN" or plan_rec["body"].get("project") != pid:
            raise DeltaRefusal("FUNDING_PLAN", "choose a current plan from this project")
        cur = FTM.saved_for(desk, plan_rec["id"]); plan = F.plan_body(plan_rec)
        trev = int(form["trev"]) if (form.get("trev") or "").isdecimal() else None
        if path == "/project/funding/debt/save":
            debt, dil = debt_terms2_from_query(q, plan), ((cur or {}).get("body") or {}).get("dilution")
        else:
            debt, dil = ((cur or {}).get("body") or {}).get("debt"), dilution_from_query(q, plan)
        FTM.save(desk, plan_rec, debt, dil, form.get("token", ""), target_rev=trev)
        return ("redirect", K.href(path.rsplit("/", 1)[0], lang, {"pid": pid, "plan": plan_rec["id"]}))
    except (DeltaRefusal, ValueError, KeyError) as exc:
        from v9.delta import funding_view as FV, web as _web
        if _web._stored_fault(exc, form):
            raise
        msg = FV.refusal(exc, lang) if isinstance(exc, DeltaRefusal) else ("Saisie invalide : " if lang == "fr" else "Invalid input: ") + str(exc)
        try:
            return ("html", 409, view(desk, lang, q, csrf, flash=msg))
        except (DeltaRefusal, ValueError, KeyError):
            return ("html", 409, FV.shell(lang, "YUCLAW", f'<p class="flash" role="alert">{e(msg)}</p>', {}))


VIEWS["/project/funding/debt"] = v_debt2
VIEWS["/project/funding/dilution"] = v_dilution


def compare_terms(desk, recs: list) -> list:
    """R03-49 wd: per compared plan version, its saved financing terms read on THAT version (derived; nothing saved). A record saved on another
    version is named, never re-read on this one; a blocked share count stays NOT_DETERMINED (never 0)."""
    out = []
    for r_ in recs:
        sv = FTM.saved_for(desk, r_["id"])
        if sv is None:
            out.append({"plan": f'{r_["id"]}@{r_["revision"]}', "state": "NONE"}); continue
        if sv["body"]["plan"]["rev"] != r_["revision"]:
            out.append({"plan": f'{r_["id"]}@{r_["revision"]}', "state": "SAVED_ON_OTHER_VERSION", "terms": f'{sv["id"]}@{sv["revision"]}', "pinned": sv["body"]["plan"]["rev"]}); continue
        rd = FTM.readings(F.plan_body(r_), sv["body"].get("debt"), sv["body"].get("dilution")); row = {"plan": f'{r_["id"]}@{r_["revision"]}', "state": "READ", "terms": f'{sv["id"]}@{sv["revision"]}'}
        if "debt" in rd:
            row["debt_first_shortfall"] = [(c["choices"], (c["first_shortfall"] or {}).get("obligation"), (c["first_shortfall"] or {}).get("date")) for c in rd["debt"]["counterfactuals"]]
        if "dilution" in rd:
            row["dilution_totals"] = [(a["price"], a["warrant_method"], a["new_shares"] if a["state"] == "DETERMINED" else "NOT_DETERMINED") for a in rd["dilution"]["aggregate"]]
            row["potential_total"] = rd["dilution"]["potential_total"] if not rd["dilution"]["potential_unbounded"] else "UNBOUNDED"
        out.append(row)
    return out


def compare_terms_html(desk, recs: list, lang: str) -> str:
    rows = compare_terms(desk, recs)
    if all(r_["state"] == "NONE" for r_ in rows):
        return ""
    ND = _tr(lang, "not determined", "non déterminé"); li = []
    for r_ in rows:
        if r_["state"] == "NONE":
            txt = _tr(lang, "no saved financing terms", "aucune modalité de financement enregistrée")
        elif r_["state"] == "SAVED_ON_OTHER_VERSION":
            txt = _tr(lang, f'terms {r_["terms"]} were saved on version {r_["pinned"]}: not read on this version', f'modalités {r_["terms"]} enregistrées sur la version {r_["pinned"]} : non lues sur cette version')
        else:
            parts = []
            for ch, ob, dt in r_.get("debt_first_shortfall") or []:
                lab = ", ".join(f"{k}={v}" for k, v in ch.items()) or _tr(lang, "as stated", "tel qu’indiqué")
                parts.append(_tr(lang, f"debt terms ({lab}): first payment not paid {ob} {dt}" if ob else f"debt terms ({lab}): every listed payment paid",
                                 f"modalités de dette ({lab}) : premier paiement non payé {ob} {dt}" if ob else f"modalités de dette ({lab}) : chaque paiement listé payé"))
            for p_, m, n in r_.get("dilution_totals") or []:
                parts.append(_tr(lang, f"at {p_}" + (f" ({m})" if m else "") + f": new shares {ND if n == 'NOT_DETERMINED' else V.num(n, lang) if '/' not in str(n) else n}",
                                 f"à {p_}" + (f" ({m})" if m else "") + f" : actions nouvelles {ND if n == 'NOT_DETERMINED' else V.num(n, lang) if '/' not in str(n) else n}"))
            if "potential_total" in r_:
                pt = r_["potential_total"]
                parts.append(_tr(lang, "potential maximum: " + ("unbounded" if pt == "UNBOUNDED" else str(pt)), "maximum potentiel : " + ("non borné" if pt == "UNBOUNDED" else str(pt))))
            txt = "; ".join(parts)
        li.append(f'<li data-terms-compare="{e(r_["plan"])}" data-terms-state="{e(r_["state"])}">{e(r_["plan"])}{e(_frtypo.colon(lang))} {e(txt)}</li>')
    return f'<section data-terms-compare-section="1"><h2>{e(_tr(lang, "Saved financing terms of each compared version", "Modalités de financement enregistrées de chaque version comparée"))}</h2><ul class=c>{"".join(li)}</ul></section>'


# ---------------------------------------------------------------- R03-49 wd (order 3D): financing stress page (read only; nothing saved)
from v9.delta import fstress as FS  # noqa: E402

STRESS_KEYS = ("plan", "go", "k", "max") + tuple(f"sh_{i}_{s}" for i in (1, 2, 3, 4) for s in ("kind", "item", "vals", "shares"))
STATE_KEYS["/project/funding/stress"] = STRESS_KEYS
ROUTES = ROUTES + ("/project/funding/stress",)
W["stress"] = ("Financing stress", "Tension de financement")
_SH_WHERE = {"CASH": "pool", "TIMING": "receipt", "FX": "receipt", "DEBT": "obligation", "DILUTION": "action", "FX_RATE": "rate"}


def stress_from_query(q) -> dict:
    def whole(name, dflt):
        v = (V.q1(q, name) or "").strip()
        if not v:
            return dflt
        if not v.isdecimal():
            raise DeltaRefusal("FSTRESS_INPUT", f"{name}: a whole number")
        return int(v)
    req = {"schema": FS.SCHEMA, "removals": {"k": whole("k", 2), "max_evals": whole("max", FS.DEFAULT_EVALS)}}
    sh = []
    for i in (1, 2, 3, 4):
        kind = (V.q1(q, f"sh_{i}_kind") or "").strip()
        if not kind:
            continue
        if kind not in FS.SHOCKS:
            raise DeltaRefusal("FSTRESS_INPUT", f"shock {i}: choose a kind")
        vals = [x.strip() for x in (V.q1(q, f"sh_{i}_vals") or "").split(";") if x.strip()]
        if kind in ("CASH", "FX", "DILUTION", "FX_RATE"):
            vals = [_num_in(x, f"shock {i}", "FSTRESS_INPUT") for x in vals]
        s = {"kind": kind, _SH_WHERE[kind]: (V.q1(q, f"sh_{i}_item") or "").strip(), "values": vals}
        if kind == "FX_RATE":                                                 # R03-49 wx: the rate's number on the plan (1, 2, ...)
            s["rate"] = int(s["rate"]) if s["rate"].isdecimal() else s["rate"]
        if kind == "DILUTION":
            s["shares"] = _num_in(V.q1(q, f"sh_{i}_shares"), f"shock {i} shares", "FSTRESS_INPUT")
        sh.append(s)
    if sh:
        req["shocks"] = sh
    return req


SX = {"en": {"lead": "Read only: the saved plan is never changed. Every case is a fresh run of the same funding-plan engine.",
             "rem": "Draws and equity issues failing together", "k": "How many fail together (1 to 4)", "max": "Most engine runs (1 to 2048)",
             "shock": "Shock", "kind": "kind", "item": "item of the plan", "vals": "stated values (';')", "shares": "shares issued (dilution)",
             "kinds": {"": "—", "CASH": "cash on hand (amount)", "TIMING": "receipt date", "FX": "receipt × stated ratio", "DEBT": "payment brought forward (date)", "DILUTION": "issue price (proceeds = price × shares)", "FX_RATE": "stated exchange rate (item = its number on the plan)"},
             "run": "Run the stress", "sizes": "Sets of {j}: {t} of {n} tried", "abstain": "Bound reached after {e} runs: {m} set(s) not tried. Nothing is said about them.",
             "none": "No tried set leaves a listed payment unpaid.", "first": "First set that breaks the plan: without {s}, {ob} is not paid in full on {d} (re-run: same result).",
             "minimal": "Smallest breaking sets (every smaller part was tried and does not break): {s}.", "repair": "Smallest tested repair of that set: put back {s}.",
             "ctrl": "In every smallest breaking set: {s}.", "noctrl": "No single item is in every smallest breaking set.",
             "nonmono": "Not monotone: without {s} the plan does not break although a part of that set does.",
             "sh_h": "Combined shocks", "sh_counts": "{n} combinations tried: {w} work, {f} fail, {o} not valid or not decided; none skipped.",
             "sh_first": "First failing combination in the listed order: {s}; first payment not paid: {ob} on {d} (re-run: same result).",
             "sh_small": "Fewest shocks that fail: {s}.", "sh_rep": "Smallest tested repair: undo {s}.", "sh_ctrl": "Changing only {v} to {b} changes the result.",
             "sh_none": "No tried combination fails.", "withheld": "No removal was tried: an item in another currency has no usable rate, so the plan as stated is not computed in full and nothing is said about any set.", "scope": "Only the listed items and values were tried; no answer is given outside them. No probability is implied."},
      "fr": {"lead": "Lecture seule : le plan enregistré n’est jamais modifié. Chaque cas est un nouveau calcul du même moteur de plan de financement.",
             "rem": "Tirages et émissions d’actions qui échouent ensemble", "k": "Combien échouent ensemble (1 à 4)", "max": "Nombre maximal de calculs (1 à 2048)",
             "shock": "Choc", "kind": "type", "item": "élément du plan", "vals": "valeurs indiquées (« ; »)", "shares": "actions émises (dilution)",
             "kinds": {"": "—", "CASH": "trésorerie disponible (montant)", "TIMING": "date d’encaissement", "FX": "encaissement × ratio indiqué", "DEBT": "paiement avancé (date)", "DILUTION": "prix d’émission (produit = prix × actions)", "FX_RATE": "taux de change indiqué (élément = son numéro dans le plan)"},
             "run": "Lancer la tension", "sizes": "Ensembles de {j} : {t} testés sur {n}", "abstain": "Borne atteinte après {e} calculs : {m} ensemble(s) non testé(s). Rien n’est affirmé à leur sujet.",
             "none": "Aucun ensemble testé ne laisse un paiement listé impayé.", "first": "Premier ensemble qui fait échouer le plan : sans {s}, {ob} n’est pas payé en entier le {d} (recalcul : même résultat).",
             "minimal": "Plus petits ensembles qui font échouer le plan (chaque partie plus petite a été testée et n’échoue pas) : {s}.", "repair": "Plus petite réparation testée de cet ensemble : rétablir {s}.",
             "ctrl": "Présent dans chaque plus petit ensemble : {s}.", "noctrl": "Aucun élément n’est présent dans chaque plus petit ensemble.",
             "nonmono": "Non monotone : sans {s}, le plan n’échoue pas alors qu’une partie de cet ensemble le fait échouer.",
             "sh_h": "Chocs combinés", "sh_counts": "{n} combinaisons testées : {w} fonctionnent, {f} échouent, {o} non valides ou non tranchées ; aucune n’est omise.",
             "sh_first": "Première combinaison qui échoue dans l’ordre listé : {s} ; premier paiement non payé : {ob} le {d} (recalcul : même résultat).",
             "sh_small": "Chocs les moins nombreux qui échouent : {s}.", "sh_rep": "Plus petite réparation testée : annuler {s}.", "sh_ctrl": "Changer seulement {v} à {b} change le résultat.",
             "sh_none": "Aucune combinaison testée n’échoue.", "withheld": "Aucun retrait n’a été testé : un élément dans une autre devise n’a pas de taux utilisable, le plan tel qu’indiqué n’est donc pas calculé en entier et rien n’est affirmé sur aucun ensemble.", "scope": "Seuls les éléments et valeurs listés ont été testés ; aucune réponse n’est donnée au-delà. Aucune probabilité n’est sous-entendue."}}
_frtypo.fr_tables(SX)


def _stress_form(lang, pid, plan_id, q):
    L = SX["fr" if lang == "fr" else "en"]
    body = V.hid("pid", pid) + V.hid("plan", plan_id) + V.hid("go", "1") + f"<h3>{e(L['rem'])}</h3>" + _field("k", L["k"], q, 3) + _field("max", L["max"], q, 5)
    for i in (1, 2, 3, 4):
        body += (f"<fieldset><legend>{e(L['shock'])} {i}</legend>" + _select(f"sh_{i}_kind", L["kind"], q, list(L["kinds"].items())) + _field(f"sh_{i}_item", L["item"], q, 8)
                 + _field(f"sh_{i}_vals", L["vals"], q, 26) + _field(f"sh_{i}_shares", L["shares"], q, 8) + "</fieldset>")
    return V.fm("/project/funding/stress", lang, body, "", button=L["run"], method="prg")   # R03-52 xj (XJ-PRG-01)


def _unpaid_sentence(u, lang) -> str:
    """R03-50 wf (E): the unpaid amount of the first payment not paid, as a sentence after the stress result (EN/FR)."""
    if not u:
        return ""
    t = DT.unpaid_text(u, lang, _numf(lang)); dt_ = DT.unpaid_detail_text(u, lang, _numf(lang))          # R03-51 xd (XD-DEBT-01): the detail as its own sentence
    return f' <span data-stress-unpaid="{e(u.get("unpaid") or "")}">{e(t[:1].upper() + t[1:])}.</span>' + (f' <span data-stress-unpaid-detail="1">{e(dt_)}</span>' if dt_ else "")


def stress_html(res, lang) -> str:
    from v9.delta import fxsurface as FXS                                     # R03-49 wx: the plan's rates (or why the result is withheld)
    L = SX["fr" if lang == "fr" else "en"]
    out = [FXS.html((res.get("removals") or {}).get("fx") or (res.get("shocks") or {}).get("fx"), lang)]
    js = lambda sets: " | ".join(" + ".join(s) for s in sets)  # noqa: E731
    r = res.get("removals")
    if r and r["state"] == "WITHHELD_FX":
        out.append(f'<section data-stress-removals="WITHHELD_FX"><h3>{e(L["rem"])}</h3><p class="una" data-stress-first="WITHHELD">{e(L["withheld"])}</p></section>'); r = None
    if r:
        out.append(f'<section data-stress-removals="{e(r["state"])}"><h3>{e(L["rem"])}</h3><ul class=c>')
        out += [f'<li data-stress-size="{s["size"]}" data-stress-tried="{s["tried"]}" data-stress-sets="{s["sets"]}">{e(L["sizes"].format(j=s["size"], t=s["tried"], n=s["sets"]))}</li>' for s in r["sizes"]]
        out.append("</ul>")
        if r["state"] != "COMPLETE":
            out.append(f'<p data-stress-abstain="1">{e(L["abstain"].format(e=r["evaluations"], m=sum(s["not_tried"] for s in r["sizes"])))}</p>')
        c = r["counterexample"]
        if c is None:
            out.append(f'<p data-stress-first="">{e(L["none"])}</p>')
        else:
            out.append(f'<p data-stress-first="{e("+".join(c["removed"]))}" data-stress-replayed="{int(c["replayed"])}">{e(L["first"].format(s=" + ".join(c["removed"]), ob=c["first_shortfall"]["obligation"], d=c["first_shortfall"]["date"]))}{_unpaid_sentence(c.get("first_shortfall_unpaid"), lang)}</p>')
            out.append(f'<p data-stress-minimal="{e(js(r["minimal_breaking"]))}">{e(L["minimal"].format(s=js(r["minimal_breaking"])))}</p>')
            out.append(f'<p data-stress-repair="{e(js(r["smallest_tested_repair"]["put_back"]))}">{e(L["repair"].format(s=" | ".join(" + ".join(x) for x in r["smallest_tested_repair"]["put_back"])))}</p>')
            out.append(f'<p data-stress-controlling="{e(",".join(r["controlling_items"]))}">{e(L["ctrl"].format(s=", ".join(r["controlling_items"])) if r["controlling_items"] else L["noctrl"])}</p>')
        out += [f'<p data-stress-nonmonotone="{e("+".join(x["set"]))}">{e(L["nonmono"].format(s=" + ".join(x["set"])))}</p>' for x in r["non_monotone"][:5]]
        out.append("</section>")
    s = res.get("shocks")
    if s:
        c = s["counts"]
        out.append(f'<section data-stress-shocks="{s["explored"]}"><h3>{e(L["sh_h"])}</h3><p>{e(L["sh_counts"].format(n=s["explored"], w=c["WORKS"], f=c["FAILS"], o=c["OMITTED"] + c["UNDECIDED"]))}</p>')
        f = s["first_failure"]
        if f is None:
            out.append(f'<p data-stress-shock-first="">{e(L["sh_none"])}</p>')
        else:
            lab = ", ".join(f"{k} = {v}" for k, v in f["shocks"].items())
            out.append(f'<p data-stress-shock-first="{e(",".join(f["moved"]))}">{e(L["sh_first"].format(s=lab, ob=f["first_shortfall"]["obligation"], d=f["first_shortfall"]["date"]))}{_unpaid_sentence(f.get("first_shortfall_unpaid"), lang)}</p>')
            sm = " | ".join(", ".join(k + " = " + x["shocks"][k] for k in x["moved"]) for x in s["smallest_failing"])
            out.append(f'<p data-stress-shock-smallest="{len(s["smallest_failing"])}">{e(L["sh_small"].format(s=sm))}</p>')
            rp = s["smallest_tested_repair"]
            if rp["revert"]:
                out.append(f'<p data-stress-shock-repair="{e(js(rp["revert"]))}">{e(L["sh_rep"].format(s=" | ".join(" + ".join(x) for x in rp["revert"])))}</p>')
        out += [f'<p data-stress-shock-controls="{e(x["variable"])}">{e(L["sh_ctrl"].format(v=x["variable"], b=x["to"]))}</p>' for x in s["controlling"]]
        out += [f'<p data-search-nonmonotone="{e(x["variable"])}">{e(MS.nm_text(x, lang))}</p>' for x in s["non_monotone"][:3]]      # R03-51 xd: words, not the bare name
        out.append("</section>")
    out.append(f'<p class="mut">{e(L["scope"])}</p>')
    return "".join(out)


def v_stress(desk, lang, q, csrf, flash=None):
    from v9.delta import funding_view as FV
    rec, pid, plan_id, r_, out = _head(desk, lang, q, "/project/funding/stress", "stress")
    out.insert(1, f'<p>{e(SX["fr" if lang == "fr" else "en"]["lead"])}</p>')
    if r_ is not None:
        out.append(_stress_form(lang, pid, plan_id, q))
        if V.q1(q, "go"):
            try:
                out.append(stress_html(FS.run(F.plan_body(r_), stress_from_query(q)), lang))
            except DeltaRefusal as exc:
                out.append(_refusal_html(exc, lang))
    return FV.shell(lang, w_("stress", lang), "".join(out) + _foot(lang, pid, plan_id), q, flash=flash)


VIEWS["/project/funding/stress"] = v_stress
