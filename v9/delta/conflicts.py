"""A focused conflict queue for a project (V10 R03-13 W9). Observations are grouped only when they could be the same scoped quantity. Different periods or a stock against a flow are explained differences, not errors.
Same-origin representations are not independent confirmation; independence that cannot be shown stays unknown. A newer document never replaces an older one for a historical cutoff."""
from __future__ import annotations

import itertools

from v9.delta import observation as O, research as R, rproject as P, srcindex as SI
from v9.delta.contracts import DeltaRefusal

KINDS = ("CONFLICT", "NON_COMPARABLE", "MISSING_SCOPE", "AMBIGUOUS_CONVENTION", "SUPERSEDED_REPRESENTATION", "AGREE")
EXPLAIN = ("CONVENTION", "RESTATEMENT", "TIMING_DIFFERENCE", "UNRESOLVED_SOURCE")


def _pubs(desk, sha):
    return ((SI.load(desk.root) or {}).get("documents", {}).get(sha) or {})


def origin_relation(desk, a: dict, b: dict) -> dict:
    """SAME_DOCUMENT, SAME_ORIGIN (a representation of one issuer document) or UNKNOWN."""
    sa, sb = a["sha"], b["sha"]
    if sa == sb:
        return {"relation": "SAME_DOCUMENT", "independent": False}
    da, db = _pubs(desk, sa), _pubs(desk, sb); ea = {e["url"] for e in da.get("events") or []}; eb = {e["url"] for e in db.get("events") or []}
    acca = {p.get("accession") for p in da.get("publication") or [] if p.get("accession")}; accb = {p.get("accession") for p in db.get("publication") or [] if p.get("accession")}
    if acca & accb:
        return {"relation": "SAME_ORIGIN", "independent": False, "basis": "same filing accession"}
    if ea & eb:
        return {"relation": "SAME_ORIGIN", "independent": False, "basis": "same URL, a different retrieved version", "superseded_candidate": True}
    return {"relation": "UNKNOWN", "independent": None, "note": "independent origin is not established"}


def _classify(r: dict, rel: dict) -> str:
    st = r["state"]
    if rel.get("superseded_candidate"):
        return "SUPERSEDED_REPRESENTATION"
    if st == "CONFLICT" and r.get("numeric") == "OPPOSITE_SIGN":
        return "AMBIGUOUS_CONVENTION"
    if st in ("CONFLICT", "LOCATOR_CONFLICT"):
        return "CONFLICT"
    if st == "DIFFERENT_SCOPE":
        return "NON_COMPARABLE"
    if st == "INSUFFICIENT_INFORMATION":
        return "MISSING_SCOPE"
    return "AGREE"


def build(desk, rec) -> dict:
    """Pairs of readable shelf observations that share an entity and metric. Anything else is not a candidate for the same question and is not a conflict."""
    from v9.delta import source_chrono as SC
    rows = [r for r in P.shelf_rows(desk, rec) if r["state"] == "OK"]; items = []; cut = rec["body"].get("cutoff")
    groups = {}
    for r in rows:
        o = r["observation"]; groups.setdefault((o.get("entity"), o.get("metric")), []).append(r)
    for (ent, met), g in sorted(groups.items(), key=lambda kv: (str(kv[0][0]), str(kv[0][1]))):
        for a, b in itertools.combinations(g, 2):
            r = O.reconcile(a["observation"], b["observation"]); rel = origin_relation(desk, a, b)
            late = [x["oid"] for x in (a, b) if cut and P.availability(x) and SC.later_than(P.availability(x), cut)]   # R03-42 wc (R0342-WC-CHRONO-04): whole UTC day
            items.append({"group": {"entity": ent, "metric": met}, "a": a, "b": b, "reconcile": r, "origin": rel, "kind": _classify(r, rel), "after_cutoff": late})
    order = {k: i for i, k in enumerate(KINDS)}; items.sort(key=lambda i: (order[i["kind"]], str(i["group"])))
    for i, it in enumerate(items):
        it["key"] = f'q{i + 1}'
    return {"items": items, "counts": {k: sum(1 for i in items if i["kind"] == k) for k in KINDS}, "independent_confirmations_claimed": 0, "note": "Groups share an entity and metric only; agreement between same-origin representations is not independent confirmation."}


def explain(desk, rec, item: dict, kind: str, text: str, *, name: str = "") -> dict:
    if kind not in EXPLAIN:
        raise DeltaRefusal("CONFLICT_INPUT", f"choose one of {', '.join(EXPLAIN)}")
    if not (text or "").strip():
        raise DeltaRefusal("CONFLICT_INPUT", "write the explanation first; nothing was saved")
    body = {"schema": "yuclaw.conflict-note/1", "project": rec["id"], "pair": [item["a"]["oid"], item["b"]["oid"]], "digests": [item["a"]["observation"]["digest"], item["b"]["observation"]["digest"]], "kind": kind, "text": R.clean_text(text, 4000), "reconcile_state": item["reconcile"]["state"], "accepts_neither_value": True, "context": {"project_rev": rec["revision"]}}
    return R.ResearchStore(desk.root).save("CONFLICT_NOTE", body, name=name or f"Explanation: {kind}")


def notes(desk, rec) -> list:
    return [n for n in R.ResearchStore(desk.root).current("CONFLICT_NOTE") if n["body"]["project"] == rec["id"]]
