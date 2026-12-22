"""Guided authoring of a new bounded draft question (V10 R03-11 W2). No JSON editing, no free text interpreter, no new engine.

Two templates over the thesis engine's existing funds_cover type:
  FLOOR       cash available for operations stays at or above a declared floor at every period end of a bounded horizon;
  OBLIGATION  a specified scheduled obligation is met under the only supported financing policy. When the case states a
              calendar date for it, a payment-date checkpoint is added (its allocation of annual flows is a visible ASSUMPTION);
              when it does not, the period-end question is offered and the payment-date question stays explicitly UNRESOLVED.

Inputs come from an existing thesis version on the chosen case (values, origins, open questions), never from a new estimate.
A case is eligible only if its information cutoff is at or before the selected cutoff AND its citations pass the chronology
audit; later evidence is listed separately and can never be selected. Saving appends a named draft to the existing thesis
journal under a new id: `status` stays DRAFT, no fact review or policy approval is created. A revision is a new journal version;
a later case is adopted only through an explicit rebase preview."""
from __future__ import annotations

import copy
import datetime as dt
import re
from decimal import Decimal as D

from v9.delta import chronology as CH, corrections as CO, thesis as T, thesis_view as TV, workspace as w
from v9.delta.contracts import DeltaRefusal

TEMPLATES = ("FLOOR", "OBLIGATION", "PER_SHARE")      # R03-22 A04.02: PER_SHARE = the engine's existing cash_per_share type (scenario period-end shares)
RESTRICTED_KINDS = ("project", "debt_service", "other_reserved")


def _cutoff(case) -> str:
    c = str(case.get("information_cutoff") or case.get("as_of") or "")
    return c + "T23:59:59Z" if len(c) == 10 else c


def cases_for(desk, entity) -> list[dict]:
    """Every case bound by a thesis of this entity, with its information cutoff and chronology audit (one row per case digest)."""
    st = TV.store_for(desk); seen = {}
    for tid in TV.theses_for(desk, entity):
        for r in [x for x in st.records() if x["thesis_id"] == tid]:
            d = r["spec"]["case"]["digest"]; c = st.case(d)
            row = seen.setdefault(d, {"digest": d, "version": c.get("version"), "as_of": c.get("as_of"), "cutoff": _cutoff(c), "audit": CH.case_cutoff_audit(c)["status"], "theses": []})
            row["theses"].append({"tid": tid, "version": r["version"], "base_keys": sorted(r["spec"]["base"].keys())})
    return sorted(seen.values(), key=lambda r: (r["cutoff"], str(r["version"])))


def cutoffs_for(desk, entity) -> list[str]:
    return sorted({r["cutoff"] for r in cases_for(desk, entity)})


def eligibility(desk, entity, cutoff: str | None) -> dict:
    """What a selected cutoff makes available. A later or hindsight-tainted case is shown separately, never as an input."""
    rows = cases_for(desk, entity); elig = []; later = []; taint = []
    for r in rows:
        if cutoff and r["cutoff"] > cutoff:
            later.append(r)
        elif r["audit"] == "CITES_AFTER_CUTOFF":
            taint.append(r)
        else:
            elig.append(r)
    return {"cutoff": cutoff, "eligible": elig, "later": later, "hindsight": taint}


def obligations(case: dict, base: dict | None = None, exact: bool = False) -> list[dict]:
    """Payments this editor can test, inside the periods the engine evaluates: scheduled amounts (dated only when the case
    states a date) and the engine's own dated principal (a put counts only when the chosen inputs assume holders put)."""
    out = []; horizon = singles(case); a = T.engine_assumptions({"base": base or {}, "from": None, "through": None}) if base else {}
    for ob in case.get("obligations", []):
        lab = ob.get("label") or ob["key"]
        for per, amt in (ob.get("schedule") or {}).items():
            if per in horizon and D(str(amt)) > 0:
                out.append({"key": ob["key"], "label": lab, "period": per, "amount": str(amt), "date": _sched_date(ob, per), "instrument": ob.get("kind")})
    if base is not None:
        for per in horizon:
            for d in T._dated_payments(case, a, per, exact=exact):
                key = d["label"].rsplit(" ", 1)[0]; lab = next((o.get("label") or key for o in case["obligations"] if o["key"] == key), key)
                out.append({"key": key, "label": lab, "period": per, "amount": d["amount"], "date": d["date"], "instrument": d["label"].rsplit(" ", 1)[1]})
    return out


def _sched_date(ob, per):
    m = ob.get("maturity") if isinstance(ob.get("maturity"), dict) else {}
    dates = m.get("dates") if isinstance(m, dict) else None
    hits = [v for v in (dates or {}).values() if str(v).startswith(per[:4])]
    return hits[0] if len(hits) == 1 else None


def singles(case) -> list[str]:
    return [p["key"] for p in case["periods"] if p["from"] == p.get("to", p["from"]) and p["key"] in case.get("window_choices", case["window_years"])]


def restricted_accounts(case) -> list[dict]:
    return [{"key": a["key"], "kind": a["kind"], "label": a.get("label"), "opening": (a.get("opening") or {}).get("value")} for a in case.get("accounts", []) if a["kind"] in RESTRICTED_KINDS]


# ---------------------------------------------------------------- problems reported in plain language
def problem(code: str, field: str, msg_en: str, msg_fr: str) -> dict:
    return {"code": code, "field": field, "en": msg_en, "fr": msg_fr}


def _period_bounds(case, key):
    """(first day, last day) of a period as far as the case states them; None when the calendar is not derivable."""
    ps = {p["key"]: p for p in case["periods"]}; p = ps.get(key)
    if p is None:
        return None
    end = p.get("end") or (f"{key[:4]}-12-31" if re.match(r"^\d{4}$", key) else None)
    if not end:
        return None
    keys = [x["key"] for x in case["periods"]]; i = keys.index(key)
    prev_end = (case["periods"][i - 1].get("end") if i else None) or (f"{int(key[:4]) - 1}-12-31" if re.match(r"^\d{4}$", key) else None)
    if not prev_end:
        return None
    return (dt.date.fromisoformat(prev_end) + dt.timedelta(days=1)).isoformat(), end


def checkpoint_for(case, ob_row, case_rows, spec_base, exact: bool = False, full: bool = False) -> tuple[dict | None, dict | None]:
    """(checkpoint, payment-date question). A checkpoint exists only when the payment date and the period's calendar are both known."""
    per = ob_row["period"]; bounds = _period_bounds(case, per)
    qid = f"U-paydate-{ob_row['key']}-{per}"
    if not ob_row.get("date") or bounds is None:
        why_en = "the case states this payment only for the period, not by calendar date" if not ob_row.get("date") else "the period's calendar cannot be derived from the case"
        why_fr = "le dossier n'indique ce paiement que pour la période, pas par date" if not ob_row.get("date") else "le calendrier de la période n'est pas dérivable du dossier"
        return None, {"id": qid, "status": "OPEN", "question": {"en": f"On what date in {per} is the {ob_row['key']} payment due, and is the period's cash available by then? ({why_en})", "fr": f"À quelle date de {per} le paiement {ob_row['key']} est-il dû, et la trésorerie est-elle disponible à cette date ? ({why_fr})"},
                      "affects": f"payment date of {ob_row['key']} in {per}", "source_to_seek": {"en": "the instrument's payment schedule, a filing that states the due date", "fr": "l'échéancier de l'instrument, un dépôt qui indique la date d'échéance"},
                      "resolves_when": "a primary document states the calendar date of this payment", "candidates": []}
    d0 = dt.date.fromisoformat(bounds[0]); d1 = dt.date.fromisoformat(bounds[1]); dd = dt.date.fromisoformat(ob_row["date"]); n = (d1 - d0).days + 1
    if not d0 <= dd <= d1:
        return None, {"id": qid, "status": "OPEN", "question": {"en": f"The stated date {ob_row['date']} does not fall in {per}.", "fr": f"La date indiquée {ob_row['date']} ne tombe pas dans {per}."}, "affects": ob_row["key"], "source_to_seek": None, "resolves_when": "the period identity is corrected", "candidates": []}
    if full:                                                                     # R03-33: the stated linear fraction is the exact day fraction (no 6-decimal rounding)
        from fractions import Fraction as _Fr
        f = _Fr((dd - d0).days + 1, n); frac = w.xs(f); half = w.xs(f / 2)
    else:
        f = D((dd - d0).days + 1) / D(n); frac = w.s(f); half = w.s(f / 2)
    others = [r for r in case_rows if r["period"] == per and not (r["key"] == ob_row["key"] and r["instrument"] == ob_row["instrument"])]
    undated = sum((D(r["amount"]) for r in others if not r.get("date")), D(0))
    return ({"id": f"{per}@{ob_row['date']}", "period": per, "date": ob_row["date"], "label": {"en": f"payment date of {ob_row['key']} ({ob_row['date']})", "fr": f"date de paiement de {ob_row['key']} ({ob_row['date']})"},
             "dated_payments": [{"amount": ob_row["amount"], "label": ob_row["key"], "source": f"case obligation {ob_row['key']}"}], "undated_principal": {"amount": (w.exact_str if exact else w.s)(undated), "label": "other principal in this period, dates not stated — tested before and after"},
             "profiles": [{"name": f"linear ({frac} of the period elapsed)", "fractions": {"oc": frac, "cx": frac, "it": frac, "dist": frac}},
                          {"name": "operating cash back-loaded (half its linear share)", "fractions": {"oc": half, "cx": frac, "it": frac, "dist": frac}}]}, None)


def _base_from(desk, base_ref, case_digest):
    """(spec of the base thesis, problems). Inputs are taken from one existing thesis version bound to the chosen case."""
    st = TV.store_for(desk); m = re.fullmatch(r"(.+)\.v(\d+)", base_ref or "")
    if not m:
        return None, [problem("BASE", "base", "Choose the existing record that supplies the inputs.", "Choisissez le dossier existant qui fournit les données.")]
    try:
        spec = st.get(m.group(1), int(m.group(2)))["spec"]
    except DeltaRefusal:
        return None, [problem("BASE", "base", "That record does not exist.", "Ce dossier n'existe pas.")]
    if spec["case"]["digest"] != case_digest:
        return None, [problem("BASE_CASE", "base", "That record is bound to another case version; pick one bound to the chosen case.", "Ce dossier est lié à une autre version du dossier de cas ; choisissez-en un lié au dossier choisi.")]
    return spec, []


def contract_schema(f: dict) -> str:
    """R03-33 W01: which calculation contract a built question uses. A new question: spec/3 (full exact). A recorded question reopened in the
    editor keeps its own contract (calc_legacy -> spec/1, calc_dated -> spec/2) unless the explicit box calc_exact asks for spec/3."""
    if f.get("calc_exact"):
        return T.SPEC_SCHEMA_FULL
    if f.get("calc_legacy"):
        return T.SPEC_SCHEMA
    if f.get("calc_dated"):
        return T.SPEC_SCHEMA_EXACT
    return T.SPEC_SCHEMA_FULL


def _parent_spec(desk, f):
    tid = (f.get("tid") or "").strip()
    if not tid:
        return None
    try:
        return TV.store_for(desk).get(tid, int(f["v"]) if str(f.get("v") or "").isdecimal() else None)["spec"]
    except DeltaRefusal:
        return None


def build(desk, entity: str, f: dict) -> dict:
    """Normalize the form into a typed spec. Returns {"spec", "case", "problems"}; the spec is None when it cannot be built."""
    st = TV.store_for(desk); probs = []
    tpl = f.get("tpl")
    if tpl not in TEMPLATES:
        return {"spec": None, "case": None, "problems": [problem("TEMPLATE", "tpl", "Choose a question type.", "Choisissez un type de question.")]}
    el = eligibility(desk, entity, f.get("cutoff") or None); dg = f.get("case", "")
    row = next((r for r in el["eligible"] if r["digest"] == dg), None)
    if row is None:
        if any(r["digest"] == dg for r in el["later"]):
            probs.append(problem("CASE_AFTER_CUTOFF", "case", "That case uses information published after the selected cutoff. Choose an earlier case or a later cutoff.", "Ce dossier utilise de l'information publiée après la date limite choisie. Choisissez un dossier antérieur ou une date limite postérieure."))
        elif any(r["digest"] == dg for r in el["hindsight"]):
            probs.append(problem("CASE_HINDSIGHT", "case", "That case cites documents published after its own cutoff (see its correction proposal), so it cannot start a new draft.", "Ce dossier cite des documents publiés après sa propre date limite (voir sa proposition de correction) ; il ne peut pas servir de départ à un nouveau brouillon."))
        else:
            probs.append(problem("CASE", "case", "Choose a case available at the selected cutoff.", "Choisissez un dossier disponible à la date limite choisie."))
        return {"spec": None, "case": None, "problems": probs, "eligibility": el}
    case = st.case(dg); base, ps = _base_from(desk, f.get("base", ""), dg); probs += ps
    if base is None:
        return {"spec": None, "case": case, "problems": probs, "eligibility": el}
    if base["entity"] != entity or case.get("entity") != entity:
        probs.append(problem("ENTITY", "case", f"This case belongs to {case.get('entity')}, not {entity}.", f"Ce dossier appartient à {case.get('entity')}, pas à {entity}."))
    ccy, unit = T.case_unit(case); sg = singles(case); fr_, th = f.get("from", ""), f.get("through", "")
    if f.get("tpl") == "OBLIGATION" and f.get("obl") and not th and "|" in f["obl"]:      # the editor offers one payment; its period is the horizon
        th = f["obl"].split("|", 1)[1]
    if tpl == "OBLIGATION":                                 # the horizon starts where the chosen inputs start; a period before them has no inputs
        fr_ = base["from"] if base["from"] in sg else (sg[0] if sg else fr_)
    if fr_ not in sg or th not in sg or sg.index(th) < sg.index(fr_):
        probs.append(problem("PERIOD", "through", f"Choose the horizon in the order of this case's periods ({', '.join(sg)}).", f"Choisissez l'horizon dans l'ordre des périodes de ce dossier ({', '.join(sg)})."))
    op = f.get("op")
    if op not in T.OPERATORS:
        probs.append(problem("OPERATOR", "op", "Choose 'at or above' or 'above'.", "Choisissez « au moins » ou « au-dessus de »."))
    try:
        thr = T._num(f.get("thr", ""), "threshold")
    except DeltaRefusal:
        thr = None
        if str(f.get("thr", "")).startswith("not a number (French page, point): "):     # R03-52 xj (R0352-XJ-FRPOINT-01): same rule as the funding editor
            probs.append(problem("THRESHOLD", "thr", "On the French page write the decimal with a comma (0,5); a point is not accepted.",
                                 "Écrivez la décimale avec une virgule (par exemple 0,5)\u00a0; un point n’est pas accepté. Les milliers se séparent par une espace (1\u00a0234,5)."))
        else:
            probs.append(problem("THRESHOLD", "thr", "Enter the floor as a plain number in the case's unit.", "Indiquez le plancher en chiffres, dans l'unité du dossier."))
    if f.get("unit") and f["unit"] != unit:
        probs.append(problem("UNIT", "unit", f"This case is in {unit}; the question cannot use {f['unit']}.", f"Ce dossier est en {unit} ; la question ne peut pas utiliser {f['unit']}."))
    if f.get("currency") and f["currency"] != ccy:
        probs.append(problem("CURRENCY", "currency", f"This case is in {ccy}; the question cannot use {f['currency']}.", f"Ce dossier est en {ccy} ; la question ne peut pas utiliser {f['currency']}."))
    if probs:
        return {"spec": None, "case": case, "problems": probs, "eligibility": el}
    schema = contract_schema(f)                                                  # R03-33 W01: new -> spec/3 (full exact); a recorded spec/1 or spec/2 question keeps its contract unless the box is ticked
    exact = schema != T.SPEC_SCHEMA; full = schema == T.SPEC_SCHEMA_FULL
    if full and tpl == "PER_SHARE" and w.case_scales(case)["state"] == "MISMATCHED" and any(o.get("kind") == "convertible" for o in case.get("obligations") or []):
        schema = T.SPEC_SCHEMA_SHARES                                            # R03-37 W01: shares issued on conversion are counted in the case's share scale
    spec = {"schema": schema, "template": "cash_per_share" if tpl == "PER_SHARE" else "funds_cover", "entity": entity, "currency": ccy, "unit": unit, "case": {k: v for k, v in base["case"].items()}, "from": fr_, "through": th, "operator": op,
            "threshold": w.exact_str(thr) if full else w.s(thr), "financing_policy": "NO_NEW_FINANCING_INFLOWS", "base": copy.deepcopy(base["base"]), "origins": copy.deepcopy(base["origins"]), "domain": copy.deepcopy(base.get("domain") or {"axes": [], "max_evaluations": 500}),
            "alternatives": copy.deepcopy(base.get("alternatives", [])), "unknowns": copy.deepcopy(base.get("unknowns", [])), "status": "DRAFT", "version": 1, "coverage_scope": base.get("coverage_scope"),
            "authoring": {"template": tpl, "cutoff": f.get("cutoff") or el["cutoff"], "base": {"thesis_id": f["base"].rsplit(".v", 1)[0], "version": int(f["base"].rsplit(".v", 1)[1]), "spec_digest": base["spec_digest"]}, "restricted_accounts": restricted_accounts(case)},
            "question": {"en": R_NAME(f, entity), "fr": R_NAME(f, entity)}}
    if tpl == "PER_SHARE":                                   # cash available for operations at the end of `through` ÷ the scenario's own period-end shares
        spec["share_basis"] = "scenario_period_end"; spec["from"] = th if th in sg else spec["from"]
    if not (spec["domain"].get("axes")):
        spec["domain"].setdefault("max_evaluations", 500)
    if tpl == "OBLIGATION":
        rows = obligations(case, base["base"], exact=exact); key, per = (f.get("obl", "") + "|").split("|")[:2]
        ob_row = next((r for r in rows if r["key"] == key and r["period"] == per), None)
        if ob_row is None:
            return {"spec": None, "case": case, "problems": [problem("OBLIGATION", "obl", "Choose an obligation stated in this case.", "Choisissez une obligation indiquée dans ce dossier.")], "eligibility": el}
        cp, unres = checkpoint_for(case, ob_row, rows, spec["base"], exact=exact, full=full)
        if cp is not None and full:                                                # R03-33: a recorded allocation fraction is the question's assumption — kept, never re-inferred
            parent = _parent_spec(desk, f)
            pcp = next((c_ for c_ in (parent or {}).get("checkpoints") or [] if c_.get("id") == cp["id"] and c_.get("profiles")), None)
            if pcp is not None and pcp["profiles"] != cp["profiles"]:               # a recorded fraction differs from the exact day fraction: keep the recorded one
                cp["profiles"] = copy.deepcopy(pcp["profiles"])
                spec["authoring"]["allocation"] = {"fractions": "RECORDED", "from_version": int(f.get("v") or 0), "note": "the saved version's stated allocation fractions are kept as recorded (an assumption)"}
            elif pcp is not None and ((parent or {}).get("authoring") or {}).get("allocation"):
                spec["authoring"]["allocation"] = copy.deepcopy(parent["authoring"]["allocation"])      # unchanged fractions: the same provenance (an identical revision stays identical)
            else:
                spec["authoring"]["allocation"] = {"fractions": "COMPUTED", "note": "exact linear day fraction of the period (an assumption)"}
        spec["authoring"]["obligation"] = {k: ob_row.get(k) for k in ("key", "period", "date", "amount", "instrument")}
        spec["authoring"]["payment_date_supported"] = cp is not None
        spec["through"] = per
        rcs, rprobs = receipts_from_form(desk, f, case)                        # R03-28 W03: dated receipts of the payment-date check
        if rprobs:
            return {"spec": None, "case": case, "problems": rprobs, "eligibility": el}
        ordering, oprobs = order_from_form(desk, f, rcs)                       # R03-29 W01: the stated same-day order
        if oprobs:
            return {"spec": None, "case": case, "problems": oprobs, "eligibility": el}
        if ordering is not None and rcs is None:
            rcs = []                                                            # an order is a dated-check input: the dated engine runs
        if cp is not None:
            if rcs is not None:
                cp["receipts"] = rcs; cp["period_bounds"] = list(_period_bounds(case, per))
                out_ = [r_ for r_ in rcs if r_.get("date") and not cp["period_bounds"][0] <= r_["date"] <= cp["period_bounds"][1]]
                if out_:
                    return {"spec": None, "case": case, "problems": [problem("RECEIPT_DATE", f'rc_{r_["id"][1:]}_date', f'{r_["id"]}: {r_["date"]} is outside {per} ({cp["period_bounds"][0]} to {cp["period_bounds"][1]}).',
                                                                         f'{r_["id"]} : {r_["date"]} est hors de {per} ({cp["period_bounds"][0]} au {cp["period_bounds"][1]}).') for r_ in out_], "eligibility": el}
                if ordering is not None:
                    cp["ordering"] = ordering
                    eps = engine_order_problems(spec, cp)
                    if eps:
                        return {"spec": None, "case": case, "problems": eps, "eligibility": el}
            spec["checkpoints"] = [cp]
        else:
            if rcs or ordering is not None:
                return {"spec": None, "case": case, "problems": [problem("RECEIPT_NO_DATE_CHECK", "obl", "Dated receipts need a payment with a calendar date; this payment has none, so they cannot be used.", "Les encaissements datés exigent un paiement à date calendaire ; ce paiement n'en a pas, ils ne peuvent donc pas être utilisés.")], "eligibility": el}
            spec["unknowns"] = [unres] + [u for u in spec["unknowns"] if u["id"] != unres["id"]]
    return {"spec": spec, "case": case, "problems": [], "eligibility": el}


RC_ROWS = 4
RC_KEYS = ("label", "amount", "when", "date", "occ", "origin", "ref", "note")
RC_FIELDS = tuple(f"rc_{i}_{k}" for i in range(1, RC_ROWS + 1) for k in RC_KEYS) + ("rc_on",)
# R03-29 W01: the stated same-day order of the payment day (named order + up to 3 [later, earlier] edges), each with its provenance
ED_ROWS = 3
ORDER_FIELDS = ("sd_order", "sd_basis", "sd_ref", "sd_note") + tuple(f"ed_{i}_{k}" for i in range(1, ED_ROWS + 1) for k in ("later", "earlier", "basis", "ref", "note"))
RC_FIELDS = RC_FIELDS + ORDER_FIELDS + ("dv_tok",)                              # R03-30 W02 c: the derived-lineage token shown in the preview
ENGINE_ORDER_MSG = {"FPLAN_ORDER_UNKNOWN_REF": ("an edge names an event that is not in the dated check", "un ordre nomme un événement absent du contrôle daté"),
                    "FPLAN_ORDER_CYCLE": ("the stated order is a cycle (A before B and B before A)", "l'ordre indiqué forme un cycle (A avant B et B avant A)"),
                    "FPLAN_ORDER_CROSS_DATE": ("an edge relates events on different dates; a same-day order cannot relate them", "un ordre relie des événements de dates différentes ; un ordre du même jour ne peut pas les relier"),
                    "FPLAN_ORDER_CONTRADICTION": ("the stated named order contradicts a stated edge", "l'ordre nommé contredit un ordre indiqué"),
                    "FPLAN_ORDER_SELF_EDGE": ("an edge relates an event to itself", "un ordre relie un événement à lui-même"),
                    "FPLAN_ORDER_AMBIGUOUS_REF": ("an edge reference is ambiguous", "une référence d'ordre est ambiguë")}


def _ctx_exists(desk, ref):
    import re as _re
    from v9.delta import research as R
    m = _re.fullmatch(r"(CC-[0-9]{1,6})@([0-9]{1,6})", ref or "")
    if not m:
        return False
    try:
        return R.ResearchStore(desk.root).get(m.group(1), int(m.group(2)))["kind"] == "CITATION_CONTEXT"
    except DeltaRefusal:
        return False


def order_from_form(desk, f, rcs) -> tuple:
    """R03-29 W01 c: the stated same-day order, validated on the server. Returns (ordering or None, problems). Nothing stated = None:
    the engine then tests both named orders (the R03-28 behaviour). A source-stated order names a saved source context; an assumption
    needs a note. Event references are the payment 'PAY' and the receipt ids R1..R4 of this question."""
    probs = []; P = lambda code, fld, en, fr: probs.append(problem(code, fld, en, fr))
    g = lambda k: (f.get(k) or "").strip()
    sd = g("sd_order") or "UNKNOWN"; edges = []
    if sd not in T.SAME_DAY_ORDERS:
        P("ORDER", "sd_order", "Choose: not stated, receipts first or payment first.", "Choisissez : non indiqué, encaissements d'abord ou paiement d'abord."); sd = "UNKNOWN"
    def prov(prefix, what_en, what_fr):
        basis = g(f"{prefix}_basis") or "ASSUMPTION"; ref = g(f"{prefix}_ref") or None; note = g(f"{prefix}_note")
        if basis not in T.ORDER_BASES:
            P("ORDER_BASIS", f"{prefix}_basis", f"{what_en}: choose source or assumption.", f"{what_fr} : choisissez source ou hypothèse.")
        if basis == "SOURCE" and not _ctx_exists(desk, ref):
            P("ORDER_SOURCE", f"{prefix}_ref", f"{what_en}: a source-stated order names a saved source context (CC-n@revision) on this desk; nothing is assumed.", f"{what_fr} : un ordre tiré d'une source indique un contexte source enregistré (CC-n@révision) sur ce bureau ; rien n'est supposé.")
        if basis == "ASSUMPTION" and ref:
            P("ORDER_SOURCE_CONFLICT", f"{prefix}_ref", f"{what_en}: a source context is named but the basis is 'assumption'; choose one.", f"{what_fr} : un contexte source est indiqué mais la base est « hypothèse » ; choisissez.")
        if basis == "ASSUMPTION" and not note:
            P("ORDER_NOTE", f"{prefix}_note", f"{what_en}: say in the note what is assumed.", f"{what_fr} : précisez dans la note ce qui est supposé.")
        return {"basis": basis, "ref": ref if basis == "SOURCE" else None, "note": note[:200]}
    head = prov("sd", "Same-day order", "Ordre du jour") if sd != "UNKNOWN" else {}
    ids = {"PAY"} | {r_["id"] for r_ in rcs or []}; dated = {r_["id"]: r_.get("date") for r_ in rcs or []}
    for i in range(1, ED_ROWS + 1):
        later, earlier = g(f"ed_{i}_later"), g(f"ed_{i}_earlier")
        if not (later or earlier or g(f"ed_{i}_note") or g(f"ed_{i}_ref")):
            continue
        if later not in ids or earlier not in ids:
            P("ORDER_UNKNOWN_EVENT", f"ed_{i}_later", f"Order {i}: choose the payment (PAY) and a receipt of this question (R1-R4) that exists.", f"Ordre {i} : choisissez le paiement (PAY) et un encaissement existant de cette question (R1-R4)."); continue
        if later == earlier:
            P("ORDER_SELF", f"ed_{i}_later", f"Order {i}: an event cannot come after itself.", f"Ordre {i} : un événement ne peut pas venir après lui-même."); continue
        if any(x != "PAY" and not dated.get(x) for x in (later, earlier)):
            P("ORDER_DATE_UNKNOWN", f"ed_{i}_later", f"Order {i}: a receipt whose date is unknown cannot be ordered within a day.", f"Ordre {i} : un encaissement de date inconnue ne peut pas être ordonné dans la journée."); continue
        edges.append({"later": later, "earlier": earlier, **prov(f"ed_{i}", f"Order {i}", f"Ordre {i}")})
    if probs:
        return None, probs
    if sd == "UNKNOWN" and not edges:
        return None, []
    return {"semantics": T.ORDER_SEMANTICS, "same_day": sd, **head, "edges": edges}, []


def engine_order_problems(spec, cp) -> list:
    """The dated plan engine's own order checks (unknown reference, cycle, cross-date, contradiction) before anything is saved."""
    from v9.delta import fplan as F
    try:
        pl = T.dated_plan(spec, cp, "0", sum((D(x["amount"]) for x in cp.get("dated_payments") or []), D(0)))
        F.validate(pl); F.ordering_check(pl)
        return []
    except DeltaRefusal as exc:
        en, fr = ENGINE_ORDER_MSG.get(exc.code, (str(exc), str(exc)))
        return [problem(exc.code, "sd_order", f"{en} ({exc.code}); nothing was saved.", f"{fr} ({exc.code}) ; rien n'a été enregistré.")]


class _NoAmount(Exception):
    pass


DERIVED_MSG = {"DERIVED_INPUT_REF": ("name the saved period bridge as BR-n@revision (open it from the project's Period bridge page)", "indiquez le pont entre périodes enregistré sous la forme BR-n@révision (depuis la page Pont entre périodes du projet)"),
               "DERIVED_INPUT_BRIDGE_MISSING": ("that period bridge is not saved on this desk; nothing is assumed", "ce pont entre périodes n'est pas enregistré sur ce bureau ; rien n'est supposé"),
               "DERIVED_INPUT_KIND_UNSUPPORTED": ("only a saved 'subtract a nested cumulative period' bridge can feed a question amount", "seul un pont « soustraire une période cumulée incluse » enregistré peut alimenter un montant"),
               "DERIVED_INPUT_SOURCE_MISSING": ("a document behind this bridge cannot be read now; the derived amount cannot be used", "un document de ce pont ne peut pas être lu maintenant ; le montant dérivé ne peut pas être utilisé"),
               "DERIVED_INPUT_SOURCE_CHANGED": ("a cell behind this bridge now reads differently from what the bridge pinned; make a new bridge from the current cells", "une cellule de ce pont se lit maintenant autrement que la valeur épinglée ; refaites un pont à partir des cellules actuelles"),
               "DERIVED_INPUT_AMOUNT": ("the amount of a derived row comes from its bridge; leave it empty or equal to the derived value", "le montant d'une ligne dérivée vient de son pont ; laissez-le vide ou égal à la valeur dérivée"),
               "DERIVED_INPUT_OCCURRENCE": ("a historical derived flow can only be an assumed or planned future receipt, never 'received' or 'capacity'", "un flux historique dérivé ne peut être qu'un encaissement futur supposé ou prévu, jamais « reçu » ni « capacité »"),
               "DERIVED_INPUT_ASSUMPTION_NOTE": ("say in the note what you assume in using this past flow as a future receipt", "précisez dans la note ce que vous supposez en utilisant ce flux passé comme encaissement futur")}


def _dp(code, fld, rid):
    en, fr = DERIVED_MSG.get(code, (code, code))
    return problem(code, fld, f"{rid}: {en} ({code}); nothing was saved.", f"{rid} : {fr} ({code}) ; rien n'a été enregistré.")


def derived_from_ref(desk, rid, i, ref, g) -> tuple:
    """R03-30 W02 a/c: the lineage of a saved BRIDGE record as a derived-input block, after revalidating its pinned cells on this desk NOW
    (bridges.reopen). Returns (derived or None, problems)."""
    import re as _re
    from v9.delta import bridges as B, research as R
    m = _re.fullmatch(r"(BR-[0-9]{1,6})@([0-9]{1,6})", ref or "")
    if not m:
        return None, [_dp("DERIVED_INPUT_REF", f"rc_{i}_ref", rid)]
    try:
        rec = R.ResearchStore(desk.root).get(m.group(1), int(m.group(2)))
    except DeltaRefusal:
        return None, [_dp("DERIVED_INPUT_BRIDGE_MISSING", f"rc_{i}_ref", rid)]
    b = rec["body"]
    if rec["kind"] != "BRIDGE" or b.get("op") != "SUBTRACT_NESTED" or (b.get("result") or {}).get("state") != "DERIVED":
        return None, [_dp("DERIVED_INPUT_KIND_UNSUPPORTED", f"rc_{i}_ref", rid)]
    ro = B.reopen(desk, rec)
    if ro["state"] == "UNRESOLVED_INPUT_MISSING":
        return None, [_dp("DERIVED_INPUT_SOURCE_MISSING", f"rc_{i}_ref", rid)]
    if ro["state"] != "RECOMPUTED_SAME":
        return None, [_dp("DERIVED_INPUT_SOURCE_CHANGED", f"rc_{i}_ref", rid)]
    res = b["result"]; probs = []
    if g.get("amount") and T._num(g["amount"], "amount") != D(res["result"]["value"]) if _is_num(g.get("amount")) else bool(g.get("amount")):
        probs.append(_dp("DERIVED_INPUT_AMOUNT", f"rc_{i}_amount", rid))
    if (g.get("occ") or "ASSUMED") not in T.DERIVED_OCCURRENCES:
        probs.append(_dp("DERIVED_INPUT_OCCURRENCE", f"rc_{i}_occ", rid))
    if not g.get("note"):
        probs.append(_dp("DERIVED_INPUT_ASSUMPTION_NOTE", f"rc_{i}_note", rid))
    lng = b.get("long") or b["inputs"][0]["observation"]["digest"]
    ops = [{"role": "LONGER" if x["observation"]["digest"] == lng else "SHORTER", **{k: x.get(k) for k in ("oid", "observation", "url", "published_at", "retrieved_at", "availability_basis")}} for x in b["inputs"]]
    dv = {"semantics": T.DERIVED_SEMANTICS, "kind": T.DERIVED_KIND, "operation": {"engine": B.ENGINE, "op": "SUBTRACT_NESTED"}, "bridge": {"id": rec["id"], "revision": rec["revision"]},
          "operands": ops, "result": {k: res["result"].get(k) for k in ("value", "scale", "currency", "unit", "entity", "metric", "measure", "period", "digest")}, "equation": res.get("equation"),
          "support": "WEAKEST_OPERAND: UNREVIEWED (both operands located at pinned cells; their meaning is not reviewed)", "target": {"field": "receipts[].amount", "meaning": "ASSUMED_FUTURE_RECEIPT_EQUAL_TO_HISTORICAL_FLOW"}}
    return dv, probs


def derived_status(desk, ref) -> dict:
    """R03-30 W03: the current state of a derived amount's bridge on this desk (its pinned cells re-read now) and any revised successor
    produced by a committed source revision (a BRIDGE whose derived_from.bridge is this version). Read only."""
    import re as _re
    from v9.delta import bridges as B, research as R
    m = _re.fullmatch(r"(BR-[0-9]{1,6})@([0-9]{1,6})", ref or "")
    if not m:
        return {"state": "NOT_A_BRIDGE_REF", "successors": []}
    st = R.ResearchStore(desk.root)
    try:
        rec = st.get(m.group(1), int(m.group(2)))
        state = B.reopen(desk, rec)["state"]
    except DeltaRefusal:
        state = "BRIDGE_MISSING"
    succ = [{"ref": f'{r["id"]}@{r["revision"]}', "value": ((r["body"].get("result") or {}).get("result") or {}).get("value"), "equation": (r["body"].get("result") or {}).get("equation"),
             "source_revision": ((r["body"].get("derived_from") or {}).get("source_revision") or {}).get("txn")}
            for r in st.current("BRIDGE") if (r["body"].get("derived_from") or {}).get("bridge") == {"id": m.group(1), "rev": int(m.group(2))}]
    return {"state": state, "successors": succ}


def _is_num(v) -> bool:
    try:
        T._num(v, "x"); return True
    except DeltaRefusal:
        return False


def derived_token(spec) -> str | None:
    """R03-30 W02 c: the identity of every derived lineage in a question (bridge version + operand and result digests). A save whose
    preview showed another token is stale."""
    rows = [(r_["id"], r_["ref"], [o_["observation"]["digest"] for o_ in r_["derived"]["operands"]], r_["derived"]["result"]["digest"]) for cp in spec.get("checkpoints") or [] for r_ in cp.get("receipts") or [] if r_.get("derived")]
    return w.digest(rows)[:24] if rows else None


def receipts_from_form(desk, f, case=None) -> tuple:
    """R03-28 W03 c: the dated receipts typed on the form, validated here (the server), not only by the browser. Returns (receipts or None, problems).
    None = the dated engine is not requested (no row and no 'use dated receipts' box): the question keeps its R03-11 allocation check.
    A date is required unless the row explicitly says it is unknown; an unknown date is stored as null and never defaulted."""
    import re as _re
    from v9.delta import research as R
    rows, probs = [], []
    P = lambda code, fld, en, fr: probs.append(problem(code, fld, en, fr))
    for i in range(1, RC_ROWS + 1):
        g = {k: (f.get(f"rc_{i}_{k}") or "").strip() for k in RC_KEYS}
        if not any(g[k] for k in ("label", "amount", "date", "ref", "note")):
            continue
        rid = f"R{i}"
        try:
            if (g["origin"] or "") == "DERIVED" and not g["amount"]:
                raise _NoAmount()
            amt = T._num(g["amount"], f"{rid} amount")
            if amt < 0:
                P("RECEIPT_AMOUNT", f"rc_{i}_amount", f"{rid}: a receipt is a non-negative amount.", f"{rid} : un encaissement est un montant positif ou nul."); amt = None
        except _NoAmount:
            amt = None
        except DeltaRefusal:
            P("RECEIPT_AMOUNT", f"rc_{i}_amount", f"{rid}: enter the amount as a plain number in the case's unit (for example 20 or 20.5).", f"{rid} : indiquez le montant en chiffres dans l'unité du dossier (par exemple 20 ou 20.5)."); amt = None
        when = g["when"] or "DATE"
        if when not in ("DATE", "UNKNOWN"):
            P("RECEIPT_DATE", f"rc_{i}_when", f"{rid}: say whether the date is known.", f"{rid} : indiquez si la date est connue.")
        date = None
        if when == "UNKNOWN":
            if g["date"]:
                P("RECEIPT_DATE_CONFLICT", f"rc_{i}_date", f"{rid}: a date is given but the row says the date is unknown; keep one.", f"{rid} : une date est donnée alors que la ligne indique une date inconnue ; n'en gardez qu'une.")
        elif not g["date"]:
            P("RECEIPT_DATE_MISSING", f"rc_{i}_date", f"{rid}: give the receipt date (YYYY-MM-DD) or choose 'date unknown'. A missing date is never assumed.", f"{rid} : indiquez la date (AAAA-MM-JJ) ou choisissez « date inconnue ». Une date manquante n'est jamais supposée.")
        elif not _re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", g["date"]):
            P("RECEIPT_DATE", f"rc_{i}_date", f"{rid}: write the date as YYYY-MM-DD.", f"{rid} : écrivez la date au format AAAA-MM-JJ.")
        else:
            try:
                dt.date.fromisoformat(g["date"]); date = g["date"]
            except ValueError:
                P("RECEIPT_DATE", f"rc_{i}_date", f"{rid}: {g['date']} is not a calendar date.", f"{rid} : {g['date']} n'est pas une date du calendrier.")
        occ = g["occ"] or "ASSUMED"; origin = g["origin"] or "ASSUMPTION"
        if occ not in T.RECEIPT_OCCURRENCES:
            P("RECEIPT_OCCURRENCE", f"rc_{i}_occ", f"{rid}: choose received, assumed, planned or capacity.", f"{rid} : choisissez reçu, supposé, prévu ou capacité.")
        if origin not in T.RECEIPT_ORIGINS:
            P("RECEIPT_ORIGIN", f"rc_{i}_origin", f"{rid}: choose where the amount comes from.", f"{rid} : choisissez l'origine du montant.")
        ref = g["ref"] or None
        derived = None
        if origin == "DERIVED":                                                  # R03-30 W02: a saved period bridge as an ASSUMED future amount
            derived, dprobs = derived_from_ref(desk, rid, i, ref, g)
            probs += dprobs
            if derived is not None:
                amt = D(derived["result"]["value"])
        if origin == "SOURCE":
            m = _re.fullmatch(r"(CC-[0-9]{1,6})@([0-9]{1,6})", ref or "")
            if not m:
                P("RECEIPT_SOURCE", f"rc_{i}_ref", f"{rid}: a source-stated amount names its saved source context as CC-n@revision.", f"{rid} : un montant tiré d'une source indique son contexte source enregistré (CC-n@révision).")
            else:
                try:
                    rec = R.ResearchStore(desk.root).get(m.group(1), int(m.group(2)))
                    if rec["kind"] != "CITATION_CONTEXT":
                        raise DeltaRefusal("RESEARCH_UNKNOWN", "not a context")
                except DeltaRefusal:
                    P("RECEIPT_SOURCE_MISSING", f"rc_{i}_ref", f"{rid}: {ref} is not a saved source context on this desk; nothing is assumed.", f"{rid} : {ref} n'est pas un contexte source enregistré sur ce bureau ; rien n'est supposé.")
                else:
                    _source_amount_problems(rec, rid, i, amt, case, P)          # R03-45 lead (R0345-ZC-04): a source-stated amount IS the cited value
        elif ref and origin != "DERIVED":
            P("RECEIPT_SOURCE_CONFLICT", f"rc_{i}_ref", f"{rid}: a source context is named but the origin is not 'source'; choose one.", f"{rid} : un contexte source est indiqué mais l'origine n'est pas « source » ; choisissez.")
        if origin == "ASSUMPTION" and not g["note"]:
            P("RECEIPT_NOTE", f"rc_{i}_note", f"{rid}: say in the note what the assumption is.", f"{rid} : précisez dans la note ce que l'hypothèse suppose.")
        rows.append({"id": rid, "label": g["label"][:80] or rid, "amount": w.s(amt) if amt is not None else g["amount"], "date": date, "date_status": "UNKNOWN" if when == "UNKNOWN" else "KNOWN",
                     "occurrence": occ, "origin": origin, "ref": ref if origin in ("SOURCE", "DERIVED") else None, "note": g["note"][:200]} | ({"derived": derived} if derived is not None else {}))
    if probs:
        return None, probs
    if not rows and (f.get("rc_on") or "") != "1":
        return None, []
    return rows, []



def _source_amount_problems(rec, rid, i, amt, case, P) -> None:
    """R03-45 lead (R0345-ZC-04): a receipt whose origin is SOURCE is stored as stated by that source, so its amount must be exactly the
    value the named context cites, in the case's money unit. Nothing is converted or rescaled; otherwise the row is refused with a typed
    problem and the customer keeps the cited value or marks the row as an assumption. Saved questions are read unchanged."""
    from v9.delta import srcrev as SR
    cit = (rec.get("body") or {}).get("citation") or {}
    if amt is None:
        return
    if cit.get("value") in (None, ""):
        P("RECEIPT_SOURCE_VALUE", f"rc_{i}_amount", f"{rid}: the source context {rec['id']} v{rec['revision']} states no amount; mark the row as an assumption instead.",
          f"{rid} : le contexte source {rec['id']} v{rec['revision']} n'indique aucun montant ; indiquez plutôt la ligne comme une hypothèse.")
        return
    if case is not None:
        want = SR._unit_pair((case.get("unit") or "").split(";")[0].strip()); got = SR._unit_pair(cit.get("unit"))
        if want is None or got is None or want != got:
            P("RECEIPT_SOURCE_UNIT", f"rc_{i}_amount", f"{rid}: the cited value is in {cit.get('unit') or 'an unstated unit'}, not in the case's unit; nothing is converted.",
              f"{rid} : la valeur citée est en {cit.get('unit') or 'une unité non indiquée'}, pas dans l'unité du dossier ; rien n'est converti.")
            return
    try:
        same = D(str(amt)) == D(str(cit["value"]))
    except Exception:                                                              # noqa: BLE001 -- an unreadable cited value is never a match
        same = False
    if not same:
        P("RECEIPT_SOURCE_VALUE", f"rc_{i}_amount", f"{rid}: the amount {w.s(amt)} is not the value {cit['value']} cited by {rec['id']} v{rec['revision']}; enter the cited value or mark the row as an assumption.",
          f"{rid} : le montant {w.s(amt)} n'est pas la valeur {cit['value']} citée par {rec['id']} v{rec['revision']} ; indiquez la valeur citée ou indiquez la ligne comme une hypothèse.")

def R_NAME(f, entity):
    from v9.delta.research import clean_text
    return clean_text(f.get("name") or f"{entity} question", 160) or f"{entity} question"


def check(spec, case) -> list[dict]:
    """Run the engine's own validation; each reason becomes a plain-language problem saying how to recover."""
    try:
        T.validate(spec, case)
        return []
    except DeltaRefusal as exc:
        out = []
        for part in str(exc).split("; "):
            code = part.split(":")[0].strip()
            out.append(problem(code, "general", part, part))
        return out


def statement(spec, lang) -> str:
    op = {"en": {">=": "at or above", ">": "strictly above"}, "fr": {">=": "au moins à", ">": "strictement au-dessus de"}}[lang if lang == "fr" else "en"][spec["operator"]]
    unit = TV.unit_label(spec, lang); au = spec.get("authoring") or {}
    if spec.get("template") == "cash_per_share":
        return (f"{spec['entity']} : la trésorerie disponible pour l'exploitation à la fin de {spec['through']} divisée par les actions diluées de fin de période du scénario reste {op} {spec['threshold']} ({spec['currency']} par action), sans nouveau financement."
                if lang == "fr" else f"{spec['entity']}: cash available for operations at the end of {spec['through']} divided by the scenario's own period-end diluted shares stays {op} {spec['threshold']} ({spec['currency']} per share), with no new financing.")
    if lang == "fr":
        s = f"{spec['entity']} : la trésorerie disponible pour l'exploitation reste {op} {spec['threshold']} ({unit}) à chaque fin de période de {spec['from']} à {spec['through']}, sans nouveau financement."
    else:
        s = f"{spec['entity']}: cash available for operations stays {op} {spec['threshold']} ({unit}) at every period end from {spec['from']} through {spec['through']}, with no new financing."
    ob = au.get("obligation")
    if ob and spec.get("checkpoints"):
        s += (f" Contrôle au {ob['date']} : paiement {ob['key']} de {ob['amount']}." if lang == "fr" else f" Checked on {ob['date']}: the {ob['key']} payment of {ob['amount']}.")
        cp0 = spec["checkpoints"][0]
        if "receipts" in cp0:                                                  # R03-28 W03: on-time coverage is checked with the dated receipts
            n = len(cp0["receipts"])
            s += (f" Le paiement à l'échéance est vérifié avec {n} encaissement(s) daté(s) : un encaissement postérieur ne rend pas le paiement ponctuel." if lang == "fr"
                  else f" On-time payment is checked with {n} dated receipt(s): a later receipt does not make the payment on time.")
    elif ob:
        s += (f" Le paiement {ob['key']} de {ob['amount']} n'est testé qu'en fin de période ; sa date reste non résolue." if lang == "fr" else f" The {ob['key']} payment of {ob['amount']} is tested at period end only; its date stays unresolved.")
    return s


def statement_page(spec, lang) -> str:
    """R03-44 yj (R0343-XL-ENGINE-FR): statement() as a PAGE shows it. The French template words are set in French typography (’, U+00A0
    before ; : ! ?); the spec's stored strings keep their bytes. Research briefs, packages and files keep calling statement() (their bytes
    and digests do not change)."""
    s = statement(spec, lang)
    if lang != "fr":
        return s
    from v9.delta import frtypo as _F
    out = _F.fr_generated(s, statement(spec, "en"), _F.stored_strings(spec))
    t = str(spec.get("threshold"))                                     # R03-51 xj (R0351-XJ-THRDISP-01): a decimal floor is written the French way
    if re.fullmatch(r"-?\d+\.\d+", t):                                  # on a French page (0,5); statement() (files) keeps "0.5"
        out = out.replace(f" {t} (", f" {t.replace('.', ',')} (", 1)
    return out


def inputs_table(spec) -> dict:
    groups = {"SOURCE": [], "INTERPRETATION": [], "ASSUMPTION": []}
    for path, val in T._leaves(spec["base"]):
        o = T._origin_for(spec, path) or {}
        g = {"SOURCE": "SOURCE", "DERIVED": "INTERPRETATION"}.get(o.get("origin"), "ASSUMPTION")
        groups[g].append({"path": path, "value": val, "origin": o.get("origin"), "note": o.get("note"), "ref": o.get("ref"), "as_of": o.get("as_of"), "quote": o.get("quote")})
    return groups


def next_id(desk, entity) -> str:
    st = TV.store_for(desk)
    return f"Q-{entity}-{1 + sum(1 for i in st.ids() if i.startswith(f'Q-{entity}-'))}"


def _changed(a, b):
    return {k: (a.get(k), b.get(k)) for k in ("template", "from", "through", "operator", "threshold") if a.get(k) != b.get(k)}


def save(desk, entity: str, f: dict) -> dict:
    """Validate and append a draft. `tid` given: a new revision of that draft; otherwise a new id. Writes only the thesis journal."""
    b = build(desk, entity, f)
    if b["problems"]:
        raise DeltaRefusal("QUESTION", "; ".join(p["en"] for p in b["problems"]))
    probs = check(b["spec"], b["case"])
    if probs:
        raise DeltaRefusal("QUESTION", "; ".join(p["en"] for p in probs))
    st = TV.store_for(desk); tid = (f.get("tid") or "").strip()
    tok = derived_token(b["spec"])                                                # R03-30 W02 c: a derived amount is saved only from its own preview
    if tok is not None:
        if not f.get("dv_tok"):
            raise DeltaRefusal("DERIVED_INPUT_NOT_PREVIEWED", "a derived amount is saved only from a preview of its operands; preview again (nothing was saved)")
        if f["dv_tok"] != tok:
            raise DeltaRefusal("DERIVED_INPUT_STALE", "the derived amount's bridge or operands changed after the preview; preview again (nothing was saved)")
        same = _same_content_draft(st, entity, b["spec"], tid)
        if same is not None:                                                     # an identical retry returns the saved draft: no second effect
            return {"tid": same["thesis_id"], "version": same["version"], "spec_digest": same["spec_digest"], "is_owner_decision": False, "idempotent": True}
    if tid:
        if not tid.startswith("Q-"):
            raise DeltaRefusal("QUESTION_NOT_DRAFT", "only authored drafts (Q-…) can be revised from the editor")
        cur = st.get(tid); fv = int(f.get("v") or cur["version"])
        if fv != cur["version"]:
            raise DeltaRefusal("QUESTION_STALE", f"{tid} is at version {cur['version']}: reopen the latest draft and revise it")
    else:
        tid = next_id(desk, entity)
    rec = st.save(b["spec"], thesis_id=tid, note=R_NAME(f, entity))
    return {"tid": tid, "version": rec["version"], "spec_digest": rec["spec_digest"], "is_owner_decision": False}


def content_digest(spec) -> str:
    """The journal content rule: a draft's spec without its version bookkeeping (spec_digest, version, parent_digest)."""
    return w.digest({k: v for k, v in spec.items() if k not in ("spec_digest", "version", "parent_digest")})


def _same_content_draft(st, entity, spec, tid):
    """The latest version of a draft of this entity (or of `tid`) whose content equals `spec` (journal content rule), else None."""
    content = content_digest
    want = content(spec); ids = [tid] if tid else [i for i in st.ids() if i.startswith(f"Q-{entity}-")]
    for i in ids:
        try:
            cur = st.get(i)
        except DeltaRefusal:
            continue
        if content(cur["spec"]) == want:
            return cur
    return None


def _version(v) -> int:
    """R03-18 F02: the requested draft version as the store's integer. Input int() cannot read is a typed refusal; whether that
    version exists is still decided by the thesis store (DeltaRefusal THESIS)."""
    try:
        return int(v)
    except (TypeError, ValueError):
        raise DeltaRefusal("QUESTION_REBASE_VERSION", "the draft version is missing or is not a whole number") from None


def rebase_preview(desk, tid, v, new_digest) -> dict:
    """What a later case would change for one saved draft. Nothing is written; `rebase_save` is the only write."""
    st = TV.store_for(desk); rec = st.get(tid, _version(v)); spec = rec["spec"]; old = st.case(spec["case"]["digest"]); new = st.case(new_digest)
    if new.get("entity") != spec["entity"]:
        raise DeltaRefusal("QUESTION_REBASE", f"{new.get('entity')} is not {spec['entity']}")
    if CH.case_cutoff_audit(new)["status"] == "CITES_AFTER_CUTOFF":
        raise DeltaRefusal("QUESTION_REBASE", "that case cites documents after its own cutoff; it cannot be a rebase target")
    n = T.rebind(spec, new, "explicit rebase preview")
    d = CO.compare_cases(old, new); probs = check(n, new)
    res_old = T.run_thesis(spec, old); res_new = T.run_thesis(n, new) if not probs else None
    return {"tid": tid, "from_version": rec["version"], "old_case": {"version": old.get("version"), "cutoff": _cutoff(old), "digest": spec["case"]["digest"]}, "new_case": {"version": new.get("version"), "cutoff": _cutoff(new), "digest": new_digest},
            "financial_differences": [{k: r[k] for k in ("path", "old", "new")} for r in d["financial"]][:60], "financial_count": len(d["financial"]), "problems": probs,
            "result_old": {k: res_old["base"].get(k) for k in ("status", "binding_period", "binding_margin")},
            "result_new": None if res_new is None else {k: res_new["base"].get(k) for k in ("status", "binding_period", "binding_margin")},
            "statement": "the draft keeps its own inputs and condition; only the bound case changes. Earlier versions stay as they were.", "contract": T.contract_of(spec)}


def rebase_save(desk, tid, v, new_digest) -> dict:
    st = TV.store_for(desk); rec = st.get(tid, _version(v)); new = st.case(new_digest)
    if not tid.startswith("Q-"):
        raise DeltaRefusal("QUESTION_NOT_DRAFT", "only authored drafts can be rebased here")
    cur = st.get(tid)
    if cur["version"] != rec["version"]:
        raise DeltaRefusal("QUESTION_STALE", f"{tid} is at version {cur['version']}: rebase from the latest draft")
    n = T.rebind(rec["spec"], new, "explicit rebase confirmed in the editor")
    out = st.save(n, thesis_id=tid, note="rebased to a later case by explicit preview")
    return {"tid": tid, "version": out["version"], "spec_digest": out["spec_digest"], "is_owner_decision": False}
