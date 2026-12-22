"""Reserve R1/R2/R4 (R03-11). R1: a saved source request reusable across case versions, matched only by identity, metric, period and
availability. R2: a compact review-session draft for up to five questions, whose notes survive a restart and decide nothing. R4: suggested
locations when a stored passage is not found exactly; a suggestion, never a verified quotation. EN/FR, no script, escaped."""
from __future__ import annotations

import difflib
import pathlib

from v9.delta import desk as K, passages as P, research as R, source_view as SV, watch_adapter as WA
from v9.delta.contracts import DeltaRefusal

MAX_SESSION = 5


# ---------------- R1
def save_request(desk, *, entity, metric, period, source_class, question_id, thesis_id=None) -> dict:
    if not (entity and metric and period):
        raise DeltaRefusal("SOURCE_REQUEST", "a source request needs an entity, a metric and a period")
    return R.ResearchStore(desk.root).save("SOURCE_REQUEST", {"entity": entity, "metric": metric, "period": period, "source_class": source_class, "question_id": question_id, "thesis_id": thesis_id, "note": "research request; it does not fetch or accept anything"}, name=f"{entity} {metric} {period}")


def matches(req: dict, doc: dict) -> dict:
    """Does a document answer this request? Identity, metric and period must match; a similar title never counts."""
    why = []
    if doc.get("entity") != req["entity"]:
        why.append(f'entity {doc.get("entity")!r} is not {req["entity"]!r}')
    if doc.get("metric") != req["metric"]:
        why.append(f'metric {doc.get("metric")!r} is not {req["metric"]!r}')
    if doc.get("period") != req["period"]:
        why.append(f'period {doc.get("period")!r} is not {req["period"]!r}')
    if not doc.get("available_at"):
        why.append("the document's availability time is not stated")
    return {"answers_request": not why, "why_not": why}


# ---------------- R2
def new_session(desk, *, name, matters: list) -> dict:
    if not 1 <= len(matters) <= MAX_SESSION:
        raise DeltaRefusal("REVIEW_SESSION", f"a session groups 1 to {MAX_SESSION} questions")
    return R.ResearchStore(desk.root).save("REVIEW_SESSION", {"matters": [{"matter": m, "note": "", "state": "OPEN"} for m in matters], "note": "draft working notes; every actual decision uses its own per-action page"}, name=name)


def note(desk, session_id, matter, text) -> dict:
    st = R.ResearchStore(desk.root); r = st.get(session_id); body = {"matters": [dict(m) for m in r["body"]["matters"]], "note": r["body"]["note"]}
    if not any(m["matter"] == matter for m in body["matters"]):
        raise DeltaRefusal("REVIEW_SESSION", f"{matter} is not in this session")
    for m in body["matters"]:
        if m["matter"] == matter:
            m["note"] = R.clean_text(text, 1000); m["state"] = "NOTED"
    return st.save("REVIEW_SESSION", body, parent=r, name=r["name"])


# ---------------- R4
def location_candidates(desk, url: str, quote: str, k: int = 3, sha: str | None = None) -> dict:
    """Candidate spans when an exact match fails. A bounded sliding-window similarity; it writes nothing and changes no quotation."""
    if not quote or len(quote) < 20:
        return {"status": "NOT_ATTEMPTED", "candidates": []}
    snaps = SV.snapshots(desk, url); snaps = [s_ for s_ in snaps if s_["sha256"] == sha] if sha else snaps
    if len(snaps) != 1:                                                       # no copy, or several and none selected: nothing to search
        return {"status": "SOURCE_PENDING" if not snaps else "UNPINNED_SEVERAL_COPIES", "candidates": []}
    snap = snaps[0]; raw, _w = SV._read(desk, snap)
    if raw is None:
        return {"status": "SOURCE_PENDING", "candidates": []}
    view = P.text_view(raw); t = view["text"]
    if t.find(quote) >= 0:
        return {"status": "EXACT_MATCH_EXISTS", "candidates": []}
    win = len(quote); step = max(8, win // 3); head = " ".join(quote.split()[:3]); starts = [m_.start() for m_ in __import__("re").finditer(__import__("re").escape(head[:18]), t)] or list(range(0, max(1, len(t) - win), step))[:4000]
    sm = difflib.SequenceMatcher(autojunk=False); sm.set_seq2(quote); scored = []
    for s_ in starts[:4000]:
        seg = t[s_: s_ + win + 20]; sm.set_seq1(seg); r_ = sm.quick_ratio()
        if r_ > 0.6:
            sm.set_seq1(seg); scored.append((sm.ratio(), s_, seg))
    scored = sorted(scored, key=lambda x: -x[0])[:k]
    return {"status": "CANDIDATES" if scored else "NO_CANDIDATE", "note": "suggestions only: not a verified quotation or an accepted interpretation; the stored quotation and the archived document are unchanged", "candidates": [{"similarity": round(sc, 3), "char_start": st_, "context_before": t[max(0, st_ - 60): st_], "span": seg, "context_after": t[st_ + len(seg): st_ + len(seg) + 60]} for sc, st_, seg in scored], "document_sha256": snap["sha256"]}
