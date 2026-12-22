"""A saved brief of one funding-plan version (V10 R03-16B-FIX; F15 B1). Before this repair the plan's printable brief was a rendered
view only, so nothing could version it. The saved form is a NOTE with body schema yuclaw.funding-brief/1 (the same record kind the
product already uses for saved financing-comparison briefs): a typed reference to the exact plan version, the exact source-context
versions its items cite (with their state at composition), the recomputed result and claims built only from those. It is never
edited: a new plan version gets a new brief (the printable page offers "Save this brief"; a source revision regenerates it).
Draft research only: not a fact review, not an approval and not a recommendation."""
from __future__ import annotations

from v9.delta import citectx as CX, fplan as F, research as R, workspace as w
from v9.delta.contracts import DeltaRefusal

SCHEMA = "yuclaw.funding-brief/1"


def _num(v):
    return F.fs(v) if v is not None and not isinstance(v, str) else v


def compose(desk, plan_rec: dict, *, contexts: dict | None = None) -> dict:
    """The brief body of one saved plan version. `contexts` ({item: context record}) is used only by a source revision whose new
    contexts are staged (not yet readable through the normal store); otherwise each cited context is read at its pinned version."""
    st = R.ResearchStore(desk.root); body = F.plan_body(plan_rec); ctx_states = CX.plan_context_states(desk, body)
    res = F.run(body, context_states=ctx_states); s0 = res["scenarios"][0]["outcomes"] if res.get("scenarios") else {}
    sources, warnings, claims = [], [], []
    for x in F._context_items(body):
        cr = x.get("context_ref"); item = x.get("id") or x.get("key")
        if x.get("context_warning"):
            warnings.append({"item": item, **x["context_warning"]})
        if not cr:
            continue
        rec = (contexts or {}).get(item)
        if rec is None:
            try:
                rec = st.get(cr["id"], cr["rev"])
            except DeltaRefusal:
                rec = None
        state = next((c.get("state") for c in ctx_states if c.get("item") == item), None)
        # R03-22H: an explicit amount binding of this item ('<item>:<field>' row) that conflicts makes the item's state CONFLICT;
        # the brief never calls an item SUPPORTED while its amount is not the cited value
        bad = next((c for c in ctx_states if str(c.get("item") or "").startswith(f"{item}:") and c.get("state") == "CONFLICT" and str(c.get("reason") or "").startswith("AMOUNT_SOURCE_")), None)
        cit = (rec or {}).get("body", {}).get("citation") or {}; loc = (rec or {}).get("body", {}).get("locator") or {}
        sources.append({"item": item, "origin": x.get("origin"), "context": {"id": cr["id"], "rev": cr["rev"]}, "state": "CONFLICT" if bad else (state or ("MISSING" if rec is None else None)), "document": cit.get("sha256"),
                        "locator": {k: loc.get(k) for k in ("table", "row", "col", "row_label")}, "cited_value": cit.get("value"), "unit": cit.get("unit"),
                        **({"amount_conflict": {"reason": bad["reason"], "plan_amount": x.get("gross" if "gross" in x and "amount" not in x else "amount")}} if bad else {})})
    claims.append({"id": "plan", "kind": "QUESTION", "en": f"Plan: {body.get('label') or plan_rec.get('name')}.", "fr": f"Plan : {body.get('label') or plan_rec.get('name')}.",
                   "ref": {"plan": {"id": plan_rec["id"], "rev": plan_rec["revision"]}}})
    claims.append({"id": "claim", "kind": "CALCULATION", "en": f"Recomputed statement: {res['claim']['state']}.", "fr": f"Énoncé recalculé : {res['claim']['state']}.", "ref": {"result_digest": res["result_digest"]}, "value": res["claim"]["state"]})
    obls = [{"id": o["id"], "paid": _num(o.get("paid")), "unpaid": _num(o.get("unpaid"))} for o in s0.get("obligations") or []]
    for o in obls:
        claims.append({"id": f"obl:{o['id']}", "kind": "CALCULATION", "en": f"{o['id']}: paid {o['paid']}, unpaid {o['unpaid']} ({body.get('money_unit')}).", "fr": f"{o['id']} : payé {o['paid']}, impayé {o['unpaid']} ({body.get('money_unit')}).",
                       "ref": {"result_digest": res["result_digest"], "obligation": o["id"]}, "value": o})
    if s0.get("end_cash") is not None:
        claims.append({"id": "end_cash", "kind": "CALCULATION", "en": f"End cash in the first scenario: {_num(s0['end_cash'])} ({body.get('money_unit')}).", "fr": f"Trésorerie finale du premier scénario : {_num(s0['end_cash'])} ({body.get('money_unit')}).",
                       "ref": {"result_digest": res["result_digest"]}, "value": _num(s0["end_cash"])})
    for s in sources:
        claims.append({"id": f"src:{s['item']}", "kind": "SOURCE" if s["origin"] == "SOURCE" else "INPUT", "en": f"{s['item']} ({'source' if s['origin'] == 'SOURCE' else 'assumption with a supporting context'}) cites its saved source context: document {str(s['document'])[:12]}, row {s['locator'].get('row_label')!r}, value {s['cited_value']} {s['unit'] or ''}; state {s['state']}.",
                       "fr": f"{s['item']} ({'source' if s['origin'] == 'SOURCE' else 'hypothèse avec un contexte à l’appui'}) cite son contexte source enregistré : document {str(s['document'])[:12]}, ligne {s['locator'].get('row_label')!r}, valeur {s['cited_value']} {s['unit'] or ''} ; état {s['state']}.",
                       "ref": {"context": s["context"], "document": s["document"], "locator": s["locator"]}, "value": s["cited_value"]})
        if s.get("amount_conflict"):
            pa = s["amount_conflict"]["plan_amount"]
            claims[-1]["en"] += f" This plan holds {pa}, which is not the cited value: the source does not support this amount."
            claims[-1]["fr"] += f" Ce plan contient {pa}, qui n'est pas la valeur citée : la source n'étaye pas ce montant."
    for wn in warnings:
        claims.append({"id": f"warn:{wn['item']}", "kind": "LIMIT", "en": f"{wn['item']}: its supporting context changed (value there {wn.get('old_value')} → {wn.get('new_value')}); this amount is still your assumption ({wn.get('kept_value')}), not a source fact.",
                       "fr": f"{wn['item']} : son contexte à l’appui a changé (valeur {wn.get('old_value')} → {wn.get('new_value')}) ; ce montant reste votre hypothèse ({wn.get('kept_value')}), pas un fait source.", "ref": {"item": wn["item"]}})
    out = {"schema": SCHEMA, "plan": {"id": plan_rec["id"], "rev": plan_rec["revision"], "digest": F.digest(body), "fin_digest": F.fin_digest(body)}, "project": plan_rec["body"].get("project"),
           "money_unit": body.get("money_unit"), "result": {"claim": res["claim"]["state"], "end_cash": _num(s0.get("end_cash")), "obligations": obls}, "result_digest": res["result_digest"],
           "sources": sources, "warnings": warnings, "claims": claims, "fictional": bool(body.get("fictional")),
           "statement": "a draft brief of one plan version, built only from that version and the context versions it cites; regenerated, never edited; not a fact review or approval"}
    from v9.delta import prep as PRP                                         # R03-23: the status travels with the brief (only when set)
    pr = PRP.record(desk.root)
    if pr:
        out["research_preparation"] = pr
        out["claims"].insert(0, {"id": "preparation", "kind": "LIMIT", "en": PRP.BANNER["en"] + ". " + PRP.DETAIL["en"], "fr": PRP.BANNER["fr"] + ". " + PRP.DETAIL["fr"], "ref": {"preparation": pr["provenance"]}})
    out["brief_digest"] = brief_digest(out)
    return out


def _no_ids(o):
    """The brief's content without record identities: {id, rev} references (renumbered by a fork) are dropped; item ids stay."""
    if isinstance(o, dict):
        return {k: _no_ids(v) for k, v in o.items() if not (k in ("id", "rev") and isinstance(o.get("rev"), int)) and k not in ("context",)}
    if isinstance(o, list):
        return [_no_ids(v) for v in o]
    return o


def brief_digest(b: dict) -> str:
    """Binds the content and the cited plan's content digest; record ids (which a fork renumbers) are checked separately as references."""
    c = {k: v for k, v in b.items() if k not in ("project", "brief_digest", "derived_from", "fork", "revision_txn", "research_preparation")}
    if "claims" in c:                                                         # R03-23: the workspace status is carried and shown, not part of the content digest
        c["claims"] = [x for x in c["claims"] if x.get("id") != "preparation"]
    c["plan"] = {k: c["plan"][k] for k in ("digest", "fin_digest")}
    return w.digest(_no_ids(c))


def briefs_of(desk, plan_id: str, rev: int | None = None) -> list:
    st = R.ResearchStore(desk.root)
    return [r for r in st.current("NOTE") if r["body"].get("schema") == SCHEMA and r["body"]["plan"]["id"] == plan_id and (rev is None or r["body"]["plan"]["rev"] == rev)]


def later_briefs_of(desk, plan_id: str) -> list:
    """R03-40 wc: saved briefs of this plan written by a later build (a later funding-brief version): listed by id, never replayed or read further.
    Only the plan reference is read, and only when it has the shape every brief uses."""
    from v9.delta.contracts import later_version
    st = R.ResearchStore(desk.root); out = []
    for r in st.current("NOTE"):
        b = r["body"] or {}; pl = b.get("plan")
        if later_version("funding-brief", b.get("schema")) and isinstance(pl, dict) and pl.get("id") == plan_id:
            out.append(r)
    return out


def save(desk, plan_rec: dict, *, project: str, name: str = "") -> dict:
    """Saves the brief of this exact plan version; saving the same brief again returns the saved record."""
    body = compose(desk, plan_rec); body["project"] = project
    same = [r for r in briefs_of(desk, plan_rec["id"], plan_rec["revision"]) if r["body"].get("brief_digest") == body["brief_digest"]]
    if same:
        return same[-1]
    return R.ResearchStore(desk.root).save("NOTE", body, name=name or f'Brief: {plan_rec["name"]} v{plan_rec["revision"]}')


def replay(desk, rec: dict) -> dict:
    """Recompose from the pinned plan version and compare (a saved brief is never trusted on its own)."""
    st = R.ResearchStore(desk.root); b = rec["body"]
    try:
        again = compose(desk, st.get(b["plan"]["id"], b["plan"]["rev"]))
    except DeltaRefusal as exc:
        return {"state": "NOT_REPRODUCIBLE", "why": str(exc)}
    same_refs = again["plan"] == b["plan"] and [s_["context"] for s_ in again["sources"]] == [s_["context"] for s_ in b.get("sources") or []]
    return {"state": "REPRODUCED" if again["brief_digest"] == b["brief_digest"] and same_refs else "DIFFERS", "brief_digest": b["brief_digest"], "again": again["brief_digest"], "references_equal": same_refs}
