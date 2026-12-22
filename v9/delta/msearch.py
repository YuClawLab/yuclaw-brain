"""R03-48 wf (order s14): a bounded multi-variable search over a funding plan. Contract yuclaw.fplan-search/1. Read only; nothing is saved.

Each VARIABLE has an explicit, finite list of OPTIONS; an option is a stated bundle of field values (so a larger loan can carry its own larger
repayment: the options say so, nothing is inferred). Every combination of options (the full cartesian product, at most `limit`) is run
through the unchanged funding-plan engine. Nothing is pruned: no monotonicity is assumed, and the result reports where the outcome is not
monotone along a variable's listed order.

Per combination: WORKS (every listed obligation paid when due in every tested scenario), FAILS (some obligation short when due in every
scenario), UNDECIDED (the engine leaves an obligation order- or eligibility-dependent) or OMITTED (the combination is not a valid plan: the
engine's refusal code is kept). Reported: counts searched / works / fails / undecided / omitted / pruned (always 0), the failure witness (the
stated plan, i.e. the current option of every variable, when it fails), the smallest tested recovery sets (the fewest variables changed from
their current option) with every tied alternative, each verified by a fresh forward run (the same result fingerprint), the variables whose
change ALONE changes the outcome (a displayed change is required for any 'controls' claim) and the non-monotone runs. A global result beyond
the listed options cannot be established and is not claimed."""
from __future__ import annotations

import copy
import itertools

from v9.delta import fplan as FP
from v9.delta.contracts import DeltaRefusal

SCHEMA = "yuclaw.fplan-search/1"
RESULT = SCHEMA + "#result"
MAX_COMBOS, MAX_VARS = 4096, 6
WHERE = {"receipt": "receipts", "action": "actions", "obligation": "obligations", "pool": None}


def _set(plan, s):
    w = s.get("where")
    if w == "fx_rate":                                                        # R03-49 wx: one stated rate of a /4.1 plan (1-based), e.g. its value
        rates = (plan.get("fx") or {}).get("rates") or []
        n = int(s["id"]) if str(s.get("id") or "").isdecimal() else 0
        if not 1 <= n <= len(rates) or s.get("field") not in ("rate", "date", "source"):
            raise DeltaRefusal("SEARCH_INPUT", f"fx_rate {s.get('id')!r}: not one of the plan's {len(rates)} stated rates, or not rate, date or source")
        rates[n - 1][s["field"]] = s.get("value")
        return
    if w not in WHERE:
        raise DeltaRefusal("SEARCH_INPUT", f"'where' is one of {', '.join(WHERE)}")
    items = (plan.get("opening") or {}).get("pools") or [] if w == "pool" else plan.get(WHERE[w]) or []
    key = "key" if w == "pool" else "id"
    hit = [x for x in items if x.get(key) == s.get("id")]
    if len(hit) != 1 or s.get("field") in (None, "id", "key"):
        raise DeltaRefusal("SEARCH_INPUT", f"{w} {s.get('id')!r}: not exactly one item of the plan, or no field named")
    if s.get("value") is None:
        hit[0].pop(s["field"], None)
    else:
        hit[0][s["field"]] = s["value"]


def validate(plan, spec):
    if not isinstance(spec, dict) or spec.get("schema") != SCHEMA:
        raise DeltaRefusal("SEARCH_INPUT", f"not a {SCHEMA} request")
    vs = spec.get("variables") or []
    if not 1 <= len(vs) <= MAX_VARS or len({v.get("name") for v in vs}) != len(vs):
        raise DeltaRefusal("SEARCH_INPUT", f"1 to {MAX_VARS} variables with distinct names")
    total = 1
    for v in vs:
        ops = v.get("options") or []
        if not ops or not isinstance(v.get("current"), int) or not 0 <= v["current"] < len(ops):
            raise DeltaRefusal("SEARCH_INPUT", f"variable {v.get('name')}: list its options and which one is the plan as stated (current)")
        for o in ops:
            probe = copy.deepcopy(plan)
            for s in o.get("set") or []:
                _set(probe, s)
        total *= len(ops)
    lim = min(int(spec.get("limit") or MAX_COMBOS), MAX_COMBOS)
    if total > lim:
        raise DeltaRefusal("SEARCH_LIMIT", f"{total} combinations exceed the limit of {lim}; list fewer options; nothing was searched")
    return total


def _outcome(res, plan=None):
    st = res["obligation_states"]
    if res.get("state") in ("INVALID", "ORDERING_UNRESOLVED"):
        return "OMITTED", None
    if res.get("fx_blocked") and "fx_conversions" in res:                    # R03-49 wx: a /4.1 plan whose rate is not usable: an item is out of
        return "UNDECIDED", {"fx_withheld": sorted({b.get("code") or "FX_NOT_CONVERTED" for b in res["fx_blocked"]})}   # the run; never WORKS or FAILS
    if all(v == "PAID" for v in st.values()):
        return "WORKS", None
    short = sorted((o["date"], o["id"]) for o in res["scenarios"][0]["outcomes"]["obligations"] if st.get(o["id"]) == "SHORT_WHEN_DUE")
    if short and plan is not None:                                            # R03-51 xf (XF-ALLOC-SPLIT-03): a payment that some split of the
        from v9.delta import allocexact as AX                                 # eligible cash pays (unstated allocation) is not a failure here either
        conf = AX.confirmed_short(plan, res)
        short = [x for x in short if x[1] in conf]
    if short:
        return "FAILS", {"obligation": short[0][1], "date": short[0][0]}
    return "UNDECIDED", sorted(k for k, v in st.items() if v != "PAID")


def _plan_for(plan, spec, idx):
    p = copy.deepcopy(plan)
    for v, i in zip(spec["variables"], idx):
        for s in v["options"][i].get("set") or []:
            _set(p, s)
    return p


def evaluate(plan, spec, idx):
    p = _plan_for(plan, spec, idx)
    try:
        FP.validate(p); res = FP.run(p)
    except DeltaRefusal as e:
        return {"outcome": "OMITTED", "detail": e.code, "digest": None}
    o, det = _outcome(res, p)
    out = {"outcome": o, "detail": det if o != "OMITTED" else res.get("state"), "digest": res["result_digest"]}
    if res.get("fx_conversions"):                                             # R03-49 wx: the rates this combination was computed with
        out["fx"] = [{k: c.get(k) for k in ("item", "rate", "quoted", "operation", "rate_date", "source", "exact", "settled", "policy")} for c in res["fx_conversions"]]
    return out


def value_order(v) -> tuple:
    """R03-51 xd: the option indices in increasing value when every option sets ONE field to a number (BY_VALUE); otherwise as listed
    (LISTED: a bundle of fields has no single order). Ties keep the listed order."""
    from datetime import date
    from fractions import Fraction
    vals = []
    for o in v["options"]:
        st = o.get("set") or []
        if len(st) != 1:
            return list(range(len(v["options"]))), "LISTED"
        x = str(st[0].get("value"))
        try:
            vals.append((0, Fraction(x)))
        except (ValueError, ZeroDivisionError, TypeError):
            try:
                vals.append((1, date.fromisoformat(x)))                           # a date: in date order
            except ValueError:
                return list(range(len(v["options"]))), "LISTED"
    if len({k for k, _ in vals}) != 1:
        return list(range(len(v["options"]))), "LISTED"
    return sorted(range(len(vals)), key=lambda i: (vals[i][1], i)), "BY_VALUE"


def run(plan: dict, spec: dict) -> dict:
    total = validate(plan, spec); vs = spec["variables"]; cur = tuple(v["current"] for v in vs)
    grid = {idx: evaluate(plan, spec, idx) for idx in itertools.product(*[range(len(v["options"])) for v in vs])}
    count = {k: sum(1 for g in grid.values() if g["outcome"] == k) for k in ("WORKS", "FAILS", "UNDECIDED", "OMITTED")}
    name = lambda idx: {v["name"]: v["options"][i].get("label", str(i)) for v, i in zip(vs, idx)}  # noqa: E731
    base = grid[cur]
    rec = []; proof = None
    if base["outcome"] != "WORKS":
        works = [idx for idx, g in grid.items() if g["outcome"] == "WORKS"]
        if works:
            dist = lambda idx: tuple(v["name"] for v, a, b in zip(vs, idx, cur) if a != b)  # noqa: E731
            k = min(len(dist(i)) for i in works)
            fewer = [i for i in grid if len(dist(i)) < k]                              # R03-52 xd (XD-SRCH-02): the proof against smaller sets
            for idx in sorted(i for i in works if len(dist(i)) == k):
                again = evaluate(plan, spec, idx)                                      # forward replay of the reported option
                # R03-52 xd (XD-SRCH-02): what binds: undo each change alone (a tested combination with one change fewer) and name the
                # outcome and the first listed payment it leaves unpaid
                bind = []
                for n_, (v, a, b) in enumerate(zip(vs, idx, cur)):
                    if a != b:
                        j = idx[:n_] + (b,) + idx[n_ + 1:]; g = grid[j]
                        bind.append({"undo": v["name"], "outcome": g["outcome"], "first_shortfall": g["detail"] if g["outcome"] == "FAILS" else None})
                rec.append({"changed": list(dist(idx)), "options": name(idx), "verified": again["digest"] == grid[idx]["digest"] and again["outcome"] == "WORKS", "binding": bind})
            proof = {"fewer_changes_tested": len(fewer), "none_works": all(grid[i]["outcome"] != "WORKS" for i in fewer),
                     "by_outcome": {o: sum(1 for i in fewer if grid[i]["outcome"] == o) for o in ("FAILS", "UNDECIDED", "OMITTED")}}
    controls = []
    for n, v in enumerate(vs):
        for i in range(len(v["options"])):
            if i == cur[n]:
                continue
            idx = cur[:n] + (i,) + cur[n + 1:]
            if grid[idx]["outcome"] != base["outcome"]:
                controls.append({"variable": v["name"], "from": v["options"][cur[n]].get("label"), "to": v["options"][i].get("label"), "outcome_from": base["outcome"], "outcome_to": grid[idx]["outcome"]})
    nonmono = []
    sw = lambda seq: sum(1 for a, b in zip(seq, seq[1:]) if a != b)  # noqa: E731
    for n, v in enumerate(vs):
        order, okind = value_order(v)                                         # R03-51 xd (XD-SRCH-01): ONE switch between works and fails is monotone
        for rest in itertools.product(*[range(len(w["options"])) if m != n else [None] for m, w in enumerate(vs)]):   # in either direction (R03-50
            line = [grid[rest[:n] + (i,) + rest[n + 1:]]["outcome"] for i in range(len(v["options"]))]                # flagged works, works, fails);
            listed = sw([o for o in line if o in ("WORKS", "FAILS")])                                                  # a one-number or one-date option
            byval = sw([line[i] for i in order if line[i] in ("WORKS", "FAILS")]) if okind == "BY_VALUE" else listed   # is also read in increasing value
            if listed > 1 or byval > 1:
                x = {"variable": v["name"], "others": {w["name"]: w["options"][j].get("label") for m, (w, j) in enumerate(zip(vs, rest)) if m != n}, "outcomes_in_listed_order": line}
                if okind == "BY_VALUE":
                    x.update(labels_in_value_order=[v["options"][i].get("label", str(i)) for i in order], outcomes_in_value_order=[line[i] for i in order], monotone_in_value_order=byval <= 1)
                nonmono.append(x)
    return {"schema": RESULT, "derived": True, "saved": False, "domain": {v["name"]: [o.get("label", str(i)) for i, o in enumerate(v["options"])] for v in vs},
            "searched": total, "counts": count, "pruned": 0, "stated_plan": {"options": name(cur), "outcome": base["outcome"], "detail": base["detail"]},
            "failure_witness": ({"options": name(cur), "first_shortfall": base["detail"], "result_digest": base["digest"]} if base["outcome"] == "FAILS" else None),
            "recovery": rec, "recovery_ties": len(rec) > 1, "recovery_proof": proof, "controls": controls, "non_monotone": nonmono,
            "global_result": "NOT_ESTABLISHED", "statement": "only the listed options were tested; nothing was pruned and no monotonicity was assumed"}


T = {"en": {"h": "Combinations tested", "counts": "{n} combinations tested: {w} work, {f} fail, {u} not decided, {o} not valid plans; none skipped.",
            "wit": "The plan as stated fails: first listed payment not paid {ob} on {d}.", "ok": "The plan as stated: {o}.", "rec": "Fewest changes that work ({k} of them, each re-run): {x}.",
            "norec": "No tested combination pays every listed obligation.", "proof": "All {n} tested combinations with fewer changes leave a listed payment unpaid or not decided ({f} fail, {u} not decided, {o} not valid).",
            "bind": "Each change is needed in {x}: {b}.", "bind1": "undoing {v} leaves {ob} unpaid on {d}", "bind_o": "undoing {v}: {o}", "ctl": "Changing only {v} from {a} to {b} changes the result.", "nm": "Not monotone: along {v} the results are {s}.",
            "nm_v": " In increasing value ({x}) the results are {s}: {k}.", "one": "one switch, monotone", "many": "not monotone either",
            "glob": "Only the listed options were tested; no answer is given outside them.", "o": {"WORKS": "works", "FAILS": "fails", "UNDECIDED": "not decided", "OMITTED": "not a valid plan"}},
     "fr": {"h": "Combinaisons testées", "counts": "{n} combinaisons testées : {w} fonctionnent, {f} échouent, {u} non tranchées, {o} plans non valides ; aucune n’est omise.",
            "wit": "Le plan tel qu’indiqué échoue : premier paiement listé non payé {ob} le {d}.", "ok": "Le plan tel qu’indiqué : {o}.", "rec": "Changements les moins nombreux qui fonctionnent ({k}, chacun recalculé) : {x}.",
            "norec": "Aucune combinaison testée ne paie toutes les obligations listées.", "proof": "Les {n} combinaisons testées avec moins de changements laissent toutes un paiement listé impayé ou non tranché ({f} échouent, {u} non tranchées, {o} non valides).",
            "bind": "Chaque changement est nécessaire dans {x} : {b}.", "bind1": "sans {v}, {ob} reste impayé le {d}", "bind_o": "sans {v} : {o}", "ctl": "Changer seulement {v} de {a} à {b} change le résultat.", "nm": "Non monotone : selon {v}, les résultats sont {s}.",
            "nm_v": " Par valeur croissante ({x}), les résultats sont {s} : {k}.", "one": "un seul changement, monotone", "many": "non monotone non plus",
            "glob": "Seules les options listées ont été testées ; aucune réponse n’est donnée au-delà.", "o": {"WORKS": "fonctionne", "FAILS": "échoue", "UNDECIDED": "non tranché", "OMITTED": "plan non valide"}}}


def html(res, lang, *, esc) -> str:
    L = T["fr" if lang == "fr" else "en"]; c = res["counts"]
    out = [f'<section data-search="{res["searched"]}"><h3>{esc(L["h"])}</h3><p>{esc(L["counts"].format(n=res["searched"], w=c["WORKS"], f=c["FAILS"], u=c["UNDECIDED"], o=c["OMITTED"]))}</p>']
    w = res["failure_witness"]
    out.append(f'<p data-search-witness="{esc((w or {}).get("first_shortfall", {}).get("obligation", "") if w else "")}">' + esc(L["wit"].format(ob=w["first_shortfall"]["obligation"], d=w["first_shortfall"]["date"]) if w else L["ok"].format(o=L["o"][res["stated_plan"]["outcome"]])) + "</p>")
    if res["stated_plan"]["outcome"] != "WORKS":
        sep = "\u00a0; " if lang == "fr" else "; "                           # R03-52 xd: French typography in joined lists too
        x = sep.join(", ".join(f"{k} = {v}" for k, v in r_["options"].items() if k in r_["changed"]) for r_ in res["recovery"])
        out.append(f'<p data-search-recovery="{len(res["recovery"])}">' + esc(L["rec"].format(k=len(res["recovery"]), x=x) if res["recovery"] else L["norec"]) + "</p>")
        pf = res.get("recovery_proof")                                       # R03-52 xd (XD-SRCH-02): proof against smaller sets, and what binds
        if res["recovery"] and pf:
            out.append(f'<p data-search-proof="{pf["fewer_changes_tested"]}">' + esc(L["proof"].format(n=pf["fewer_changes_tested"], f=pf["by_outcome"]["FAILS"], u=pf["by_outcome"]["UNDECIDED"], o=pf["by_outcome"]["OMITTED"])) + "</p>")
            for r_ in res["recovery"][:6]:
                if r_.get("binding"):
                    xs = ", ".join(f"{k} = {v}" for k, v in r_["options"].items() if k in r_["changed"])
                    bs = sep.join(L["bind1"].format(v=b["undo"], ob=b["first_shortfall"]["obligation"], d=b["first_shortfall"]["date"]) if b.get("first_shortfall") else L["bind_o"].format(v=b["undo"], o=L["o"][b["outcome"]]) for b in r_["binding"])
                    out.append(f'<p data-search-binding="{esc(",".join(r_["changed"]))}">' + esc(L["bind"].format(x=xs, b=bs)) + "</p>")
    out += [f'<p data-search-controls="{esc(x["variable"])}">{esc(L["ctl"].format(v=x["variable"], a=x["from"], b=x["to"]))}</p>' for x in res["controls"]]
    out += [f'<p data-search-nonmonotone="{esc(x["variable"])}">{esc(nm_text(x, lang))}</p>' for x in res["non_monotone"][:3]]
    return "".join(out) + f'<p class="mut">{esc(L["glob"])}</p></section>'


def nm_text(x, lang) -> str:
    """R03-51 xd: words for one non-monotone run (EN/FR), in increasing value when the options are single numbers."""
    L = T["fr" if lang == "fr" else "en"]; o = lambda seq: ", ".join(L["o"][r_] for r_ in seq)  # noqa: E731
    t = L["nm"].format(v=x["variable"], s=o(x["outcomes_in_listed_order"]))
    if x.get("outcomes_in_value_order"):
        t += L["nm_v"].format(x=", ".join(x["labels_in_value_order"]), s=o(x["outcomes_in_value_order"]), k=L["one"] if x["monotone_in_value_order"] else L["many"])
    return t


from v9.delta import frtypo as _frtypo  # noqa: E402
_frtypo.fr_tables(T)                                                         # French typography (no-break space before : ; ! ?)
