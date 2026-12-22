"""R03-48 wf round 2 (IR43-S6-03; owner choice SAMEDAY-PER-SCENARIO stays open): an OPT-IN, read-only per-scenario reading of same-day
payment groups. Contract yuclaw.sameday-per-scenario-reading/1. Nothing is saved; the engine's result, its digest and every recorded state
are unchanged (option C of the owner choice remains the default; this is a prototype of option A computed at read time).

The engine labels a same-day group from its FIRST tested scenario and applies that label to every scenario. Here each tested scenario
(order / allocation / placement) is read on its own: for each group of same-day payments with no stated priority, every payment order is
tested under THAT scenario (up to fplan.MAX_SAMEDAY_ORDERS):
  - every tested order pays a payment the same amount and nothing is untested -> the payment keeps its listed-order state in that scenario;
  - its paid amount differs between orders, or some orders are untested -> DAY_SHORTFALL_PRIORITY_UNKNOWN in that scenario.
The per-payment state over scenarios is one state when all agree, else ORDER_DEPENDENT; then the engine's own interleaving rule
(order_dependent_beyond_named / partial amounts) is applied unchanged. Semantics/1 plans are not read (their recorded rules apply)."""
from __future__ import annotations

import copy
import itertools
from decimal import Decimal as D

from v9.delta import fplan as FP

SCHEMA = "yuclaw.sameday-per-scenario-reading/1"
LABEL = "DAY_SHORTFALL_PRIORITY_UNKNOWN"


def _listed(x):
    return x.get("state_listed_order", x["state"])


def reading(plan: dict, res: dict | None = None) -> dict:
    plan = copy.deepcopy(plan)
    res = res if res is not None else FP.run(copy.deepcopy(plan))
    out = {"schema": SCHEMA, "derived": True, "saved": False, "engine_states": dict(res.get("obligation_states") or {})}
    if not FP.is_v2(plan):
        return out | {"state": "NOT_READ", "reason": "SEMANTICS_1"}
    if res.get("state") != "COMPUTED":
        return out | {"state": "NOT_READ", "reason": res.get("state")}
    per_scen, groups_seen = [], []
    for s in res["scenarios"]:
        pm = s.get("placement") or "BEFORE_PAYMENTS"
        c, _sim, _u, _p = FP._scenario(plan, s["order"], s["allocation"], None, pm)
        groups = FP._same_day_groups(plan, c)
        obs = {x["id"]: x for x in s["outcomes"]["obligations"]}
        states = {k: _listed(x) for k, x in obs.items()}
        rows = []
        for g in groups:
            paid_by, tested = {}, 0
            for perm in itertools.islice(itertools.permutations(g["payments"]), FP.MAX_SAMEDAY_ORDERS):
                c2, sim2, _u2, _p2 = FP._scenario(plan, s["order"], s["allocation"], {g["date"]: list(perm)}, pm)
                tested += 1
                for x in FP._outcomes(plan, c2, sim2)["obligations"]:
                    if x["id"] in g["payments"]:
                        paid_by.setdefault(x["id"], set()).add(x["paid"])
            untested = g["permutations_total"] - tested
            varying = sorted(g["payments"]) if untested else sorted(k for k, v in paid_by.items() if len(v) > 1)
            for k in varying:
                if states.get(k) != "NOT_DETERMINED_ELIGIBILITY_UNKNOWN":
                    states[k] = LABEL
            day = [obs[k] for k in g["payments"] if k in obs]
            short = None if any(x["due"] is None or x["paid"] is None for x in day) else str(sum((D(x["due"]) - D(x["paid"]) for x in day), D(0)))
            rows.append({"date": g["date"], "payments": g["payments"], "tested": tested, "untested": untested, "varying_payments": varying, "day_shortfall_listed_order": short})
            groups_seen.append(g["date"])
        per_scen.append({"name": s["name"], "states": states, "engine_states": {k: x["state"] for k, x in obs.items()}, "groups": rows})
    agg = {}
    for s in per_scen:
        for k, v in s["states"].items():
            agg.setdefault(k, set()).add(v)
    final = {k: (next(iter(v)) if len(v) == 1 else "ORDER_DEPENDENT") for k, v in agg.items()}
    inter = res.get("interleavings") or []
    for pid in sorted({p for row in inter for o in row["orders"] for p in o["differs_from_named"]}):    # the engine's rule, unchanged
        if final.get(pid) in (None, "ORDER_DEPENDENT"):
            continue
        changes = [o["differs_from_named"][pid] for row in inter for o in row["orders"] if pid in o["differs_from_named"]]
        if not (final[pid] == "SHORT_WHEN_DUE" and not any(row["untested_edge_consistent"] for row in inter) and all(x["unpaid"] is not None and D(x["unpaid"]) > 0 for x in changes)):
            final[pid] = "ORDER_DEPENDENT"
    changed_rows = [{"scenario": s["name"], "payment": k, "engine": s["engine_states"][k], "per_scenario": v} for s in per_scen for k, v in sorted(s["states"].items()) if s["engine_states"].get(k) != v]
    return out | {"state": "READ", "scenarios": per_scen, "states": final, "changed_scenario_rows": changed_rows,
                  "changed_states": {k: {"engine": out["engine_states"].get(k), "per_scenario": v} for k, v in sorted(final.items()) if out["engine_states"].get(k) != v}}


T = {"en": {"h": "Owner choice SAMEDAY-PER-SCENARIO: same-day payments read scenario by scenario (not saved, not applied)",
            "row": "In {s}, payment {p} reads {new}; the recorded result labels it {old}.", "none": "Read scenario by scenario, every payment keeps its recorded label.",
            "PAID": "paid in full", "SHORT_WHEN_DUE": "short when due", "ORDER_DEPENDENT": "depending on the same-day order", LABEL: "short on the day, priority not stated",
            "NOT_DETERMINED_ELIGIBILITY_UNKNOWN": "not determined (eligibility unknown)"},
     "fr": {"h": "Choix du propriétaire SAMEDAY-PER-SCENARIO : les paiements du même jour lus scénario par scénario (non enregistré, non appliqué)",
            "row": "Dans {s}, le paiement {p} se lit {new} ; le résultat enregistré l’étiquette {old}.", "none": "Lu scénario par scénario, chaque paiement garde son étiquette enregistrée.",
            "PAID": "payé en totalité", "SHORT_WHEN_DUE": "insuffisant à l’échéance", "ORDER_DEPENDENT": "selon l’ordre le même jour", LABEL: "insuffisant ce jour-là, priorité non indiquée",
            "NOT_DETERMINED_ELIGIBILITY_UNKNOWN": "non déterminé (admissibilité inconnue)"}}


def html(r: dict, lang: str, *, esc) -> str:
    if r.get("state") != "READ":
        return ""
    t = T["fr" if lang == "fr" else "en"]
    li = "".join(f'<li data-sameday-row="{esc(x["scenario"])}:{esc(x["payment"])}">{esc(t["row"].format(s=x["scenario"], p=x["payment"], new=t.get(x["per_scenario"], x["per_scenario"]), old=t.get(x["engine"], x["engine"])))}</li>'
                 for x in r["changed_scenario_rows"])
    body = f"<ul class=c>{li}</ul>" if li else f'<p>{esc(t["none"])}</p>'
    return f'<details data-sameday-per-scenario="{len(r["changed_scenario_rows"])}"><summary>{esc(t["h"])}</summary>{body}</details>'


from v9.delta import frtypo as _frtypo  # noqa: E402
_frtypo.fr_tables(T)
