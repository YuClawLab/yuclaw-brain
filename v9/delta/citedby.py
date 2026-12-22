"""Reverse navigation from a source document to the saved research that cites it (R03-44 yf, order §13/§14, XA-INT-TR-R).

Forward navigation (question -> evidence -> /source passage) existed; the way back did not: the /source page named no question, and a
saved citation context listed only funding-plan items as dependents. This module answers, read-only and bounded:

  * which saved question versions cite these exact bytes (a citation, an evidence entry or a case source with this sha256), and on which
    input (the citation's fact id or the path in the saved question);
  * which saved citation-context associations pin these bytes;
  * for one association, which versions of its question cite the same fact id, and whether each cites the SAME document bytes (the
    association applies) or OTHER bytes (a revised document: the association is not about that version's evidence).

Matching is by the exact sha256 only (an address alone never links research to bytes: a revised document at the same address is other
bytes). Nothing is written; no stored format changes. At most MAX_VERSIONS question versions are read per request; beyond that the answer
says it is incomplete (`limited`)."""
from __future__ import annotations

from v9.delta import research as R, thesis as T
from v9.delta.contracts import DeltaRefusal

MAX_VERSIONS = 400
MAX_LISTED = 40


def _walk(o, path=""):
    if isinstance(o, dict):
        yield path, o
        for k, v in o.items():
            yield from _walk(v, f"{path}.{k}" if path else str(k))
    elif isinstance(o, list):
        for i, v in enumerate(o):
            yield from _walk(v, f"{path}.{i}" if path else str(i))


def _hits(spec: dict, case: dict, sha: str | None, fact_id: str | None) -> list:
    out = []
    for where, obj in (("case", case), ("spec", spec)):
        for p, node in _walk(obj):
            if sha and node.get("sha256") == sha and (fact_id is None or node.get("fact_id") == fact_id):
                out.append({"path": f"{where}.{p}", "fact_id": node.get("fact_id"), "sha256": node.get("sha256")})
            elif sha is None and fact_id and node.get("fact_id") == fact_id and isinstance(node.get("sha256"), str):
                out.append({"path": f"{where}.{p}", "fact_id": fact_id, "sha256": node.get("sha256")})
    seen, uniq = set(), []
    for h in out:
        k = (h["fact_id"], h["sha256"], h["path"] if not h["fact_id"] else "")
        if k not in seen:
            seen.add(k); uniq.append(h)
    return uniq


def _versions(desk, cap):
    st = T.ThesisStore(desk.root / "theses")
    try:
        recs = st.records()
    except (DeltaRefusal, OSError, ValueError):
        return st, [], False
    latest = {}
    for r in recs:
        latest[r["thesis_id"]] = max(latest.get(r["thesis_id"], 0), r["version"])
    ordered = sorted(recs, key=lambda r: (r["thesis_id"], -r["version"]))       # newest versions first within each question
    return st, [(r, latest[r["thesis_id"]]) for r in ordered[:cap]], len(ordered) > cap


def questions_citing(desk, *, sha: str | None = None, fact_id: str | None = None, tid: str | None = None, cap: int = MAX_VERSIONS) -> dict:
    """Saved question versions whose case or spec carries a citation of these bytes (sha) and/or this fact id."""
    st, vers, limited = _versions(desk, cap); cases = {}; out = []
    for rec, last in vers:
        if tid and rec["thesis_id"] != tid:
            continue
        spec = rec.get("spec") or {}; dg = (spec.get("case") or {}).get("digest")
        if dg not in cases:
            try:
                cases[dg] = st.case(dg)
            except (DeltaRefusal, OSError, ValueError, TypeError):
                cases[dg] = None
        if cases[dg] is None:
            continue
        hits = _hits(spec, cases[dg], sha, fact_id)
        if hits:
            out.append({"tid": rec["thesis_id"], "version": rec["version"], "latest": rec["version"] == last, "entity": spec.get("entity"), "inputs": hits[:8]})
    return {"questions": out[:MAX_LISTED], "more": max(0, len(out) - MAX_LISTED), "limited": limited, "scanned": len(vers)}


def saved_question(desk, tid, version) -> dict | None:
    """R03-51 xj (R0351-XJ-DEADLINK-01): {"entity": company} when this question version is saved, else None. A link to the context page of a
    question that is not saved answers a refusal (a dead path): callers list such an association as text, with the reason, instead of a link."""
    if not tid:
        return None
    from v9.delta import thesis_view as TV
    try:
        v = int(version) if version not in (None, "") else None
        rec = TV.store_for(desk).get(tid, v)
    except (DeltaRefusal, KeyError, ValueError, TypeError, OSError):
        return None
    return {"entity": (rec.get("spec") or {}).get("entity") or ""}


def contexts_pinning(desk, sha: str) -> list:
    """Saved citation-context associations (latest revision of each) that pin these bytes. R03-51 xj: + "question_saved" / "entity"
    (whether the association's question version is saved, so a page links only to a context page that opens)."""
    try:
        recs = R.ResearchStore(desk.root).current("CITATION_CONTEXT")
    except (DeltaRefusal, OSError, ValueError):
        return []
    out = []
    for r in recs:
        if (r["body"].get("citation") or {}).get("sha256") != sha:
            continue
        tid = (r["body"].get("question") or {}).get("tid"); ver = (r["body"].get("question") or {}).get("version"); sq = saved_question(desk, tid, ver)
        out.append({"id": r["id"], "rev": r["revision"], "tid": tid, "version": ver, "fact_id": (r["body"].get("citation") or {}).get("fact_id"),
                    "question_saved": sq is not None, "entity": (sq or {}).get("entity") or ""})
        if len(out) >= MAX_LISTED:
            break
    return out


def for_document(desk, sha: str) -> dict:
    q = questions_citing(desk, sha=sha)
    return dict(q, contexts=contexts_pinning(desk, sha))


def question_versions_for_context(desk, rec: dict) -> list:
    """For one saved association: every version of its question that cites the same fact id, and whether it cites the pinned bytes."""
    b = rec["body"]; fid = (b.get("citation") or {}).get("fact_id"); pinned = (b.get("citation") or {}).get("sha256"); tid = (b.get("question") or {}).get("tid")
    if not fid or not tid:
        return []
    res = questions_citing(desk, fact_id=fid, tid=tid)
    out = []
    for q in res["questions"]:
        shas = sorted({h["sha256"] for h in q["inputs"] if h.get("fact_id") == fid})
        out.append({"tid": q["tid"], "version": q["version"], "latest": q["latest"], "entity": q["entity"], "fact_id": fid,
                    "state": "CITES_PINNED_DOCUMENT" if shas == [pinned] else ("CITES_OTHER_DOCUMENT" if pinned not in shas else "CITES_SEVERAL_DOCUMENTS"),
                    "recorded_for": q["version"] == (b.get("question") or {}).get("version")})
    return out
