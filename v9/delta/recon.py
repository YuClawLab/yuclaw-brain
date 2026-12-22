"""Source reconciliation drafts (V10 R03-13 W2). Up to four pinned observations side by side, compared on every scope, with a preview before anything is saved.
Arithmetic is an enumerated operation over typed fields: no expressions, no user code. A saved draft is research data: it reviews no fact, adopts no source and approves nothing."""
from __future__ import annotations

import itertools
import re

from v9.delta import observation as O, research as R, rproject as P, srcindex as SI, tables as TB, workspace as w
from v9.delta.contracts import DeltaRefusal

SCHEMA = "yuclaw.recon-draft/1"
MAX_SELECT = 4
ACTIONS = ("RETAIN_ALTERNATIVES", "EXPLAIN_CONVENTION", "PROPOSE_BRIDGE", "SOURCE_QUESTION")
OPS = ("NONE", "RESCALE", "NEGATE")
SCALES = ("1", "1000", "1000000", "1000000000")
CONV_KINDS = ("SCALE", "SIGN", "PRESENTATION", "DEFINITION", "RESTATEMENT")


def selection(sel: str) -> list:
    out = list(dict.fromkeys(x for x in (sel or "").split(",") if x))
    if len(out) > MAX_SELECT:
        raise DeltaRefusal("RECON_LIMIT", f"choose at most {MAX_SELECT} observations; {len(out)} were selected")
    for o in out:
        P.parse_oid(o)
    return out


def overrides(rec, o: str) -> dict:
    return next((s.get("overrides") or {} for s in ((rec or {}).get("body", {}).get("shelf") or []) if s["oid"] == o), {})


def read_all(desk, rec, oids: list, *, entity=None) -> list:
    return [P.observe(desk, o, overrides(rec, o) or ({"entity": entity} if entity else {})) for o in oids]


def compare(rows: list) -> dict:
    """Pairs among readable observations. A row that cannot be read stays in the comparison as a named gap."""
    ok = [r for r in rows if r["state"] == "OK"]; pairs = []
    for a, b in itertools.combinations(ok, 2):
        r = O.reconcile(a["observation"], b["observation"])
        pairs.append({"a": a["oid"], "b": b["oid"], "result": r})
    return {"readable": len(ok), "not_readable": [r["oid"] for r in rows if r["state"] != "OK"], "pairs": pairs}


def candidates(desk, tid: str, version=None, entity=None) -> list:
    """Observations reachable from one question's evidence: every value cell in each cited table row, at the cited version."""
    from v9.delta import evidence as E
    comp = E.completeness(desk, tid, version); out = {}; rows = comp.get("inputs") or comp.get("rows") or []
    for row in rows:
        for d in row.get("dimensions") or row.get("citations") or []:
            ci = d.get("citation") or d; sha = ci.get("sha256"); q = ci.get("quote")
            if not sha or not q:
                continue
            opened = SI.open_verified(desk.root, sha)
            if not opened or opened.get("raw") is None or opened["raw"].startswith(b"%PDF"):
                continue
            doc = TB.extract(opened["raw"])
            for t, r_ in TB.match_quote(doc, q):
                for v in r_["values"]:
                    if v["parsed"]["state"] in ("VALUE", "DASH_NO_VALUE") and v["role"] in ("VALUE", "DASH_NO_VALUE", "UNCLASSIFIED", None) or v["parsed"]["state"] == "DASH_NO_VALUE":
                        o = P.oid(sha, t["index"], v["row"], v["col"])
                        out.setdefault(o, {"oid": o, "input": row.get("label"), "fact_id": ci.get("fact_id")})
    return list(out.values())[:60]


def _statement_located(desk, sha: str, quote: str) -> bool:
    opened = SI.open_verified(desk.root, sha)
    if not opened or opened.get("raw") is None:
        return False
    doc = TB.extract(opened["raw"]); sq = lambda s: re.sub(r"\s+", " ", s or "").strip().casefold()
    return sq(quote) in sq(doc.get("text") or "") or any(sq(quote) in sq(r.get("text") or "") for t in doc["tables"] for r in t["rows"])


def _operate(desk, rows, op: str, spec: dict) -> dict:
    ok = [r for r in rows if r["state"] == "OK" and r["observation"]["state"] == "VALUE"]
    if op == "NONE":
        return {"state": "NO_OPERATION", "results": []}
    if op == "RESCALE":
        target = str(spec.get("to_scale") or "")
        if target not in SCALES:
            raise DeltaRefusal("RECON_OPERATION", f"scale must be one of {', '.join(SCALES)}")
        if len(ok) < 2:
            return {"state": "REFUSED", "reason": "NEEDS_TWO_VALUES", "results": []}
        cmp_ = compare(ok); blocked = [p for p in cmp_["pairs"] if p["result"].get("comparability") != "COMPARABLE"]
        if blocked:
            return {"state": "REFUSED", "reason": "NOT_COMPARABLE", "detail": [{"a": p["a"], "b": p["b"], "state": p["result"]["state"], "differences": p["result"].get("differences"), "missing": p["result"].get("missing")} for p in blocked], "results": []}
        res = []
        for r in ok:
            try:
                t = O.transform_scale(r["observation"], target)
            except (ValueError, ArithmeticError):
                return {"state": "REFUSED", "reason": "SCALE_NOT_EXACT", "oid": r["oid"], "results": []}
            res.append({"from": r["oid"], "observation": t, "lineage": t["notes"]["transform"]})
        return {"state": "COMPUTED", "op": "RESCALE", "results": res}
    if op == "NEGATE":
        idx = spec.get("oid"); conv_q = R.clean_text(spec.get("quote"), 600); conv_sha = spec.get("quote_sha")
        r = next((x for x in ok if x["oid"] == idx), None)
        if r is None:
            return {"state": "REFUSED", "reason": "CHOOSE_ONE_SELECTED_VALUE", "results": []}
        if not conv_q or not conv_sha or not _statement_located(desk, conv_sha, conv_q):
            return {"state": "REFUSED", "reason": "CONVENTION_NOT_LOCATED", "results": [], "note": "the convention statement must be found in the document it cites"}
        conv = {"id": spec.get("kind") or "SIGN", "statement": conv_q, "source": {"doc_sha256": conv_sha}}
        t = O.transform_sign(r["observation"], conv)
        return {"state": "COMPUTED", "op": "NEGATE", "results": [{"from": r["oid"], "observation": t, "lineage": t["notes"]["transform"]}]}
    raise DeltaRefusal("RECON_OPERATION", f"unknown operation {op!r}; choose one of {', '.join(OPS)}")


def preview(desk, rec, oids: list, action: str, op: str = "NONE", spec: dict | None = None, *, entity=None) -> dict:
    if action not in ACTIONS:
        raise DeltaRefusal("RECON_ACTION", f"unknown action {action!r}")
    if not oids:
        raise DeltaRefusal("RECON_SELECT", "select at least one observation")
    spec = spec or {}
    rows = read_all(desk, rec, oids, entity=entity); cmp_ = compare(rows); oper = _operate(desk, rows, op, spec)
    ident = {"inputs": [(r["oid"], (r.get("observation") or {}).get("digest"), r["state"]) for r in rows], "action": action, "op": op, "spec": {k: spec[k] for k in sorted(spec) if k in ("to_scale", "oid", "quote", "quote_sha", "kind", "field", "document", "explanation")}}
    return {"schema": SCHEMA + "#preview", "rows": rows, "compare": cmp_, "action": action, "op": op, "spec": spec, "operation": oper, "preview_id": w.digest(ident)}


def save(desk, rec, oids: list, action: str, op: str, spec: dict, preview_id: str, *, note: str = "", question: str | None = None, name: str = "", entity=None, supersedes: dict | None = None) -> dict:
    """Recomputes the preview now. A preview made under other inputs is refused, and nothing is written."""
    p = preview(desk, rec, oids, action, op, spec, entity=entity)
    if p["preview_id"] != preview_id:
        raise DeltaRefusal("PREVIEW_STALE", "the observations or the operation changed after this preview; review the new preview before saving")
    if p["operation"]["state"] == "REFUSED":
        raise DeltaRefusal("RECON_OPERATION", f'this operation is refused: {p["operation"]["reason"]}')
    body = {"schema": SCHEMA, "project": rec["id"] if rec else None, "question": question, "inputs": [{"oid": r["oid"], "state": r["state"], "observation": r.get("observation"), "url": r.get("url"), "published_at": r.get("published_at"), "retrieved_at": r.get("retrieved_at")} for r in p["rows"]],
            "pairs": p["compare"]["pairs"], "action": action, "operation": {"op": op, "spec": spec, "outcome": p["operation"]}, "note": R.clean_text(note, 4000), "preview_id": preview_id, "adopts_nothing": True}
    return R.ResearchStore(desk.root).save("RECONCILIATION", body, supersedes=supersedes, name=name or f"Reconciliation of {len(oids)} observation(s)")


def reopen(desk, r: dict) -> dict:
    """A saved draft against the current state of its pins. A newer document version is offered as a new draft; the saved one never changes."""
    out = []; newer = []
    for i in r["body"]["inputs"]:
        o = i["oid"]; sha = P.parse_oid(o)[0]; ov = i["observation"] or {}; labels = {"entity": ov.get("entity"), "metric": ov.get("metric"), "basis": ov.get("basis")}
        g = P.observe(desk, o, {k: v for k, v in labels.items() if v})
        state = g["state"]
        if state == "OK" and ov and {k: g["observation"].get(k) for k in ("raw", "value", "scale", "currency", "period")} != {k: ov.get(k) for k in ("raw", "value", "scale", "currency", "period")}:
            state = "SOURCE_READING_CHANGED"
        out.append({"oid": o, "state": state, "observation": ov, "current": g.get("observation"), "url": i.get("url"), "published_at": i.get("published_at")})
        if i.get("url"):
            for s_ in SI.snapshots(desk.root, i["url"]):
                if s_["sha256"] != sha:
                    newer.append({"oid": o, "newer_sha": s_["sha256"], "retrieved_at": s_.get("retrieved_at"), "url": i["url"]})
    return {"inputs": out, "newer_versions": newer, "unchanged": all(x["state"] == "OK" for x in out)}
