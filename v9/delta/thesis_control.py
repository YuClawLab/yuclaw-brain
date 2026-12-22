"""R03-45 zd (order §14): which stated assumption controls a cash-cover question's result — shown on the first screen of /thesis.

Derived only: nothing is saved; the question, its result, digests and every replay are unchanged. Scope: a full-exact (spec/3) 'funds_cover'
question with domain axes that each set ONE input within stated bounds. One input at a time, the others as in the base:
  * the engine is run at both ends of the stated range and at the current value; if the three margins lie on one line, the value where the
    margin is exactly zero is computed and RUN AGAIN (it must give margin 0, else nothing is stated for that input);
  * an input whose boundary lies inside its range CHANGES the result; they are listed closest first (distance from the current value as a
    share of the range) — the first is the controlling assumption;
  * an input that cannot meet the condition anywhere in its range states the best margin inside the range and, as arithmetic only (not
    run), the value it would need at the same rate beyond the stated limit (never a negative amount for a range that starts at zero or above);
  * an input with no value in the base (e.g. a put not in the base) is not listed: a missing input is never read as zero;
  * a non-linear response, an undecided margin or a refusal states nothing for that input.
Nothing is claimed between the points run except what the stated line implies; joint changes are on the 'What breaks it' section."""
from __future__ import annotations

from fractions import Fraction

from v9.delta import thesis as T, workspace as w
from v9.delta.contracts import DeltaRefusal

SCHEMA = "yuclaw.thesis-controlling-assumption/1"     # derived at read time; never saved


def _margin(spec, case, a):
    from v9.delta import qinverse as QI
    return QI._margin(spec, case, T.evaluate(spec, case, a))


def controls(spec: dict, case: dict) -> dict | None:
    if spec.get("template") != "funds_cover" or not T.spec_full(spec):
        return None
    axes = [x for x in ((spec.get("domain") or {}).get("axes") or []) if x.get("op") == "set" and len(x.get("paths") or []) == 1 and len(x.get("bounds") or []) == 2]
    if not axes:
        return None
    with T.contract_ctx(spec):
        a0 = T.engine_assumptions(spec); m0 = _margin(spec, case, a0)
        if m0 is None:
            return None
        strict = spec["operator"] == ">"; ok = (lambda m: m > 0) if strict else (lambda m: m >= 0)
        out = []
        for ax in axes:
            p = ax["paths"][0]
            try:
                x0 = w.q(dict(T._leaves(a0)).get(p)); lo, hi = Fraction(w.q(ax["bounds"][0])), Fraction(w.q(ax["bounds"][1]))
                at = lambda v: _margin(spec, case, T.apply_change(a0, {"op": "set", "paths": [p], "value": w.xs(v)}))   # noqa: E731
                ml, mh = at(lo), at(hi)
            except (DeltaRefusal, ArithmeticError, TypeError, ValueError):
                continue
            if ml is None or mh is None or hi <= lo or x0 is None:
                continue
            x0 = Fraction(x0); slope = (mh - ml) / (hi - lo)
            row = {"axis": ax.get("name"), "label": ax.get("label"), "path": p, "now": w.xs(x0), "lower": w.xs(lo), "upper": w.xs(hi), "slope": w.xs(slope)}
            if ml + slope * (x0 - lo) != m0:
                out.append(row | {"state": "NOT_LINEAR"}); continue
            if slope == 0:
                out.append(row | {"state": "NO_EFFECT"}); continue
            b = x0 - m0 / slope
            if lo <= b <= hi:
                try:
                    mb = at(b)
                except (DeltaRefusal, ArithmeticError):
                    mb = None
                if mb != 0:
                    out.append(row | {"state": "NOT_VERIFIED"}); continue
                out.append(row | {"state": "CHANGES_RESULT", "boundary": w.xs(b), "holds": ("ABOVE" if strict else "FROM") if slope > 0 else ("BELOW" if strict else "UP_TO"),
                                  "rank": abs(b - x0) / (hi - lo), "holds_now": ok(m0)})
            else:
                best = hi if slope > 0 else lo; mb = mh if slope > 0 else ml
                row |= {"state": "SAME_RESULT_IN_RANGE", "best_at": w.xs(best), "best_margin": w.xs(mb), "holds_now": ok(m0)}
                if not ok(mb) and not (b < 0 <= lo):                                 # arithmetic beyond the stated range; not run (never a negative amount
                    row["need_at_same_rate"] = w.xs(b)                              # for an input whose range starts at zero or above)
                out.append(row)
        ch = sorted((r for r in out if r["state"] == "CHANGES_RESULT"), key=lambda r: (r["rank"], axes.index(next(a for a in axes if a.get("name") == r["axis"]))))
        for r in ch:
            r["rank"] = w.xs(r["rank"])
        return {"schema": SCHEMA, "derived": True, "margin": w.xs(m0), "holds": ok(m0), "controlling": ch[0]["axis"] if ch else None,
                "changes_result": [r["axis"] for r in ch], "axes": ch + [r for r in out if r["state"] != "CHANGES_RESULT"]}


W = {"en": {"h": "What controls this result",
            "first": "Controlling assumption: {label} = {now}. The result changes at {b} (range {lo}–{hi}).",
            "first_none": "None of the listed inputs alone changes this result within its stated range.",
            "lead": "One input at a time, the others as in the base (each run at both ends of its range, at its current value and at the boundary):",
            "FROM": "{label}: the condition holds from {b} upward (now {now}; range {lo}–{hi}); each 1 changes the margin by {s}.",
            "ABOVE": "{label}: the condition holds above {b} (now {now}; range {lo}–{hi}); each 1 changes the margin by {s}.",
            "UP_TO": "{label}: the condition holds up to {b} (now {now}; range {lo}–{hi}); each 1 changes the margin by {s}.",
            "BELOW": "{label}: the condition holds below {b} (now {now}; range {lo}–{hi}); each 1 changes the margin by {s}.",
            "same": "{label}: no value within {lo}–{hi} changes the result; the best margin in the range is {m} at {best}.",
            "need": " At the same rate it would need {need}, beyond the stated limit (arithmetic only, not run).",
            "note": "Counts of inputs, not probabilities; joint changes are under 'What breaks it'."},
     "fr": {"h": "Ce qui détermine ce résultat",
            "first": "Hypothèse déterminante : {label} = {now}. Le résultat change à {b} (plage {lo}–{hi}).",
            "first_none": "Aucune des données listées ne change seule ce résultat dans sa plage indiquée.",
            "lead": "Une donnée à la fois, les autres comme dans le cas de base (chacune calculée aux deux bornes de sa plage, à sa valeur actuelle et au point de bascule) :",
            "FROM": "{label} : la condition est respectée à partir de {b} (actuellement {now} ; plage {lo}–{hi}) ; chaque unité change la marge de {s}.",
            "ABOVE": "{label} : la condition est respectée au-dessus de {b} (actuellement {now} ; plage {lo}–{hi}) ; chaque unité change la marge de {s}.",
            "UP_TO": "{label} : la condition est respectée jusqu’à {b} (actuellement {now} ; plage {lo}–{hi}) ; chaque unité change la marge de {s}.",
            "BELOW": "{label} : la condition est respectée au-dessous de {b} (actuellement {now} ; plage {lo}–{hi}) ; chaque unité change la marge de {s}.",
            "same": "{label} : aucune valeur dans {lo}–{hi} ne change le résultat ; la meilleure marge dans la plage est {m} à {best}.",
            "need": " Au même rythme, il faudrait {need}, au-delà de la limite indiquée (calcul arithmétique seulement, non exécuté).",
            "note": "Des données comptées, pas des probabilités ; les changements conjoints figurent sous « Ce qui la fait échouer »."}}


NONE_WHY = {"en": {"h": "What controls this result", "NOT_THIS_KIND": "Not computed for this kind of question: this summary is computed only for questions asking whether cash covers a requirement.",
                   "LEGACY_CONTRACT": "Not computed: this summary is computed only for questions saved under the full exact calculation contract (spec/3) that declare a range to test for an assumption. This question is saved under the recorded legacy contract, so no controlling assumption is named here.",
                   "NO_RANGE": "Not computed: this question declares no range to test for any of its assumptions, so no single controlling assumption can be named. Nothing is assumed in its place.",
                   "NO_MARGIN": "Not computed: the result's margin could not be computed from the stated inputs, so no controlling assumption can be named."},
            "fr": {"h": "Ce qui détermine ce résultat", "NOT_THIS_KIND": "Non calculé pour ce type de question : ce résumé n’est calculé que pour les questions demandant si la trésorerie couvre un besoin.",
                   "LEGACY_CONTRACT": "Non calculé : ce résumé n’est calculé que pour les questions enregistrées sous le contrat de calcul exact complet (spec/3) qui déclarent une plage à tester pour une hypothèse. Cette question est enregistrée sous le contrat historique ; aucune hypothèse déterminante n’est donc nommée ici.",
                   "NO_RANGE": "Non calculé : cette question ne déclare aucune plage à tester pour ses hypothèses ; aucune hypothèse déterminante ne peut donc être nommée. Rien n’est supposé à la place.",
                   "NO_MARGIN": "Non calculé : la marge du résultat n’a pas pu être calculée à partir des données indiquées ; aucune hypothèse déterminante ne peut donc être nommée."}}


def why_none(spec: dict, case: dict) -> str | None:
    """R03-45 lead (ZG-D11): why controls() gives nothing, so the page can say so instead of omitting the section silently."""
    if spec.get("template") != "funds_cover":
        return "NOT_THIS_KIND"
    if not T.spec_full(spec):
        return "LEGACY_CONTRACT"
    axes = [x for x in ((spec.get("domain") or {}).get("axes") or []) if x.get("op") == "set" and len(x.get("paths") or []) == 1 and len(x.get("bounds") or []) == 2]
    return "NO_RANGE" if not axes else "NO_MARGIN"


def html(c: dict | None, lang: str, n, why: str | None = None) -> str:
    """`n(value)` formats a number for the page (thesis_view._n). R03-45 lead (ZG-D11): without a summary, `why` (why_none) is stated."""
    if not c:
        if not why:
            return ""
        from v9.delta import desk as K
        t = NONE_WHY["fr" if lang == "fr" else "en"]
        return f'<section data-controlling-assumption="" data-controls-not-computed="{K.esc(why)}"><h3>{K.esc(t["h"])}</h3><p class="mut">{K.esc(t[why])}</p></section>'
    from v9.delta import desk as K
    t = W["fr" if lang == "fr" else "en"]; e = K.esc; lab = lambda r: f'{r.get("label") or r["axis"]} ({r["path"]})'  # noqa: E731
    ch = [r for r in c["axes"] if r["state"] == "CHANGES_RESULT"]; same = [r for r in c["axes"] if r["state"] == "SAME_RESULT_IN_RANGE"]
    if ch:
        r = ch[0]; first = t["first"].format(label=lab(r), now=n(r["now"]), b=n(r["boundary"]), lo=n(r["lower"]), hi=n(r["upper"]))
    else:
        first = t["first_none"]
    li = [f'<li data-control-axis="{e(r["axis"])}" data-boundary="{e(r["boundary"])}">' + e(t[r["holds"]].format(label=lab(r), b=n(r["boundary"]), now=n(r["now"]), lo=n(r["lower"]), hi=n(r["upper"]), s=n(r["slope"]))) + "</li>" for r in ch]
    li += [f'<li data-control-axis="{e(r["axis"])}" data-best-margin="{e(r["best_margin"])}">' + e(t["same"].format(label=lab(r), lo=n(r["lower"]), hi=n(r["upper"]), m=n(r["best_margin"]), best=n(r["best_at"]))
                                                                                                       + (t["need"].format(need=n(r["need_at_same_rate"])) if r.get("need_at_same_rate") else "")) + "</li>" for r in same]
    return (f'<section data-controlling-assumption="{e(c["controlling"] or "")}"><h3>{e(t["h"])}</h3><p><strong>{e(first)}</strong></p><p class="mut">{e(t["lead"])}</p><ul class=c>{"".join(li)}</ul>'
            f'<p class="mut">{e(t["note"])}</p></section>')


from v9.delta import frtypo as _frtypo  # noqa: E402  (French: ’ and a no-break space before ; : ! ? and inside « »)
_frtypo.fr_tables(W)
_frtypo.fr_tables(NONE_WHY)
