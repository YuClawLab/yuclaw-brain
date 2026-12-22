"""R03-49 wr (R0349-WR-EVCHANGE-01): an evidence change is previewed before anything is recomputed.

When a document that a thesis case already cites changes (a new version at the same address included), preview() shows, without writing:
  * the precise change the bound extraction rule would make (field, old value, new value, unit, period; the bytes and their availability);
  * every draft affected: the theses the rule recomputes, and the theses that cite the same address but are not rebound;
  * the answer each affected thesis gives NOW (kept: thesis versions are append-only and stay readable) and the answer the new draft
    would give, both computed by the engine (the arrival is simulated by the real importer in a throwaway copy of the desk);
  * the support withdrawn: case sources at this address whose bytes are superseded by the new version;
  * what keeps its pin (saved scenarios, boards).
confirm() recomputes only with the token of a preview that still matches (EVIDENCE_PREVIEW_STALE otherwise; nothing is written), then
checks that the result equals the preview and that every earlier answer is still readable and unchanged. Like bindings.apply_isolated,
confirm is limited to a marked isolated workspace (demonstration); a desk opts in to holding such changes on import with
watch_config.json "evidence_change": "PREVIEW_FIRST" (default unchanged: COMPUTE). Worker build (Claude), not independent."""
from __future__ import annotations

import html
import json
import pathlib
import shutil
import tempfile

from v9.delta import bindings as B, research as R, thesis as T, watch_adapter as WA, workspace as w
from v9.delta.contracts import DeltaRefusal

SCHEMA = "yuclaw.evidence-change/1"


def _finding_id(sha: str) -> str:
    return f"evidence-change-{sha[:16]}"


def _answer(root, tid, version=None) -> dict:
    st = T.ThesisStore(pathlib.Path(root) / "theses"); rec = st.get(tid, version); spec = rec["spec"]; case = st.case(spec["case"]["digest"])
    r = T.evaluate(spec, case, T.engine_assumptions(spec))
    return {"version": rec["version"], "case_version": case.get("version"), "status": r["status"], "binding_period": r.get("binding_period"), "binding_margin": r.get("binding_margin")}


def _citing(desk_root, url, bound) -> list:
    st = T.ThesisStore(pathlib.Path(desk_root) / "theses"); out = []
    for tid in st.ids():
        try:
            rec = st.get(tid); case = st.case(rec["spec"]["case"]["digest"])
        except DeltaRefusal:
            continue
        here = [s for s in case.get("sources") or [] if s.get("url") == url]
        if here:
            out.append({"thesis_id": tid, "version": rec["version"], "case_version": case.get("version"), "bound": tid in bound,
                        "sha256": sorted({s.get("sha256") for s in here if s.get("sha256")}),
                        "superseded_in_case": sorted({x for s in here for x in (s.get("supersedes_sha256") or [])})})
    return out


def _simulate(desk, url, sha, roots) -> tuple:
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="yuclaw-evchange-sim-"))
    try:
        shutil.copytree(desk.root, tmp / "desk", ignore=shutil.ignore_patterns("__pycache__", ".*.lock"))
        inbox = tmp / "inbox"; inbox.mkdir(); b, rsha = B._sim_report(url, _finding_id(sha)); (inbox / f"report-{rsha}.json").write_bytes(b)
        res = WA.import_reports(tmp / "desk", inbox=inbox, receipts=tmp / "rc", roots=roots, offline=False, hold=False)
        return B._outcome(res), B._consequences(desk.root, tmp / "desk", res)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def preview(desk, url: str) -> dict:
    """Reads only. status: NO_RULE | SOURCE_MISSING | NO_CHANGE | CHANGE_PENDING."""
    body = {"schema": SCHEMA + "#preview", "url": url, "writes": "NONE"}
    rule = next((r for r in WA.rules(desk.root) if r["source_url"] == url), None)
    if rule is None:
        return dict(body, status="NO_RULE")
    roots = B._roots(desk); snap = WA.locate_snapshot(url, roots)
    if snap is None:
        return dict(body, status="SOURCE_MISSING", rule=f'{rule["rule_id"]}@{rule.get("version", 1)}')
    cites = _citing(desk.root, url, set(rule["thesis_ids"]))
    recorded = sorted({s for c in cites if c["bound"] for s in c["sha256"]})
    body.update(rule=f'{rule["rule_id"]}@{rule.get("version", 1)}', snapshot={k: snap.get(k) for k in ("sha256", "retrieved_at", "available_at")}, recorded_sha256=recorded)
    if snap["sha256"] in recorded:
        return dict(body, status="NO_CHANGE", affected=cites)
    predicted, consequences = _simulate(desk, url, snap["sha256"], roots)
    old = {c["thesis_id"]: _answer(desk.root, c["thesis_id"]) for c in cites}
    withdrawn = [{"thesis_id": c["thesis_id"], "version": c["version"], "sha256": s, "replaced_by": snap["sha256"],
                  "state": "WITHDRAWN_ON_CONFIRMATION" if c["bound"] else "SUPERSEDED_NOT_REBOUND"}
                 for c in cites for s in c["sha256"] if s != snap["sha256"] and s not in c["superseded_in_case"]]
    keeps = B.affected(desk, {"target_thesis": rule["thesis_ids"][0]})
    after = {c["thesis_id"]: c.get("after_arrival") for c in consequences if c.get("after_arrival")}
    drafts = [{"thesis_id": c["thesis_id"], "bound": c["bound"], "version_now": c["version"], "answer_now": old[c["thesis_id"]],
               "answer_after_confirmation": after.get(c["thesis_id"]) if c["bound"] else None,
               "note": None if c["bound"] else "cites this address but is not recomputed by the rule: it keeps its answer; its support is marked superseded"} for c in cites]
    body.update(status="CHANGE_PENDING", predicted=predicted, affected_drafts=drafts, withdrawn_support=withdrawn,
                keeps_pin={"saved_scenarios": keeps["saved_scenarios_keep_their_pin"], "boards": keeps["boards_keep_their_pin"]})
    body["preview_digest"] = w.digest({"url": url, "rule": body["rule"], "snapshot": body["snapshot"], "recorded": recorded, "predicted": predicted,
                                       "old": old, "after": after, "withdrawn": withdrawn})
    return body


def confirm(desk, url: str, token: str) -> dict:
    """Recompute after confirmation only. Demonstration: marked isolated workspace (as bindings.apply_isolated)."""
    R.require_isolated(desk.root, "confirming an evidence change")
    p = preview(desk, url)
    if p["status"] != "CHANGE_PENDING":
        raise DeltaRefusal("EVIDENCE_NOTHING_TO_CONFIRM", f"no pending change for this document ({p['status']}); nothing was written")
    if p.get("preview_digest") != token:
        raise DeltaRefusal("EVIDENCE_PREVIEW_STALE", "this preview no longer matches the document, the case or the predicted result; nothing was written; open a fresh preview")
    roots = B._roots(desk); st = T.ThesisStore(desk.root / "theses"); before = {i: st.get(i)["version"] for i in st.ids()}
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="yuclaw-evchange-apply-"))
    try:
        inbox = tmp / "inbox"; inbox.mkdir(); b, rsha = B._sim_report(url, _finding_id(p["snapshot"]["sha256"])); (inbox / f"report-{rsha}.json").write_bytes(b)
        res = WA.import_reports(desk.root, inbox=inbox, receipts=tmp / "rc", roots=roots, offline=False, hold=False)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    out = B._outcome(res); after = {i: st.get(i)["version"] for i in st.ids()}
    kept = {d["thesis_id"]: _answer(desk.root, d["thesis_id"], d["version_now"]) == d["answer_now"] for d in p["affected_drafts"]}
    return {"schema": SCHEMA + "#confirmed", "outcome": out, "matches_preview": out == p["predicted"], "changed_theses": sorted(i for i in after if after[i] != before.get(i)),
            "old_answers_preserved": all(kept.values()), "old_answers": {d["thesis_id"]: d["answer_now"] for d in p["affected_drafts"]}, "withdrawn_support": p["withdrawn_support"]}


# ---------------------------------------------------------------- customer text (EN/FR); no field names, codes or paths
_TXT = {
    "en": {"title": "A cited document has changed", "doc": "Document", "avail": "available", "not_rec": "availability not recorded",
           "change": "What would change", "period": "period", "aff": "Drafts affected", "now": "Answer now (kept)", "after": "Answer after confirmation",
           "rebound": "recomputed", "notrebound": "not recomputed — keeps its answer; its support is marked superseded", "wd": "Support withdrawn on confirmation",
           "wd_b": "earlier version of this document, replaced in the new draft", "wd_n": "earlier version still cited by a draft that is not recomputed",
           "keep": "Kept as they are", "scen": "saved scenarios", "boards": "boards", "none": "none",
           "foot": "Nothing has been recomputed. Confirming computes a new draft from the new version; every earlier version and its answer stay readable.",
           "nochange": "The cited version is current: nothing to preview.", "norule": "No extraction rule names this document: nothing is recomputed from it.",
           "missing": "This document is not in the local archive: nothing is fetched from here.",
           "st": {"HOLDS": "holds", "FAILS": "fails"}, "st_other": "not determined", "margin": "margin", "v": "version"},
    "fr": {"title": "Un document cité a changé", "doc": "Document", "avail": "disponible", "not_rec": "disponibilité non consignée",
           "change": "Ce qui changerait", "period": "période", "aff": "Brouillons touchés", "now": "Réponse actuelle (conservée)", "after": "Réponse après confirmation",
           "rebound": "recalculé", "notrebound": "non recalculé — garde sa réponse\u202f; son appui est marqué remplacé", "wd": "Appui retiré à la confirmation",
           "wd_b": "version antérieure de ce document, remplacée dans le nouveau brouillon", "wd_n": "version antérieure encore citée par un brouillon non recalculé",
           "keep": "Conservés tels quels", "scen": "scénarios enregistrés", "boards": "tableaux", "none": "aucun",
           "foot": "Rien n’a été recalculé. La confirmation calcule un nouveau brouillon à partir de la nouvelle version\u202f; chaque version antérieure et sa réponse restent consultables.",
           "nochange": "La version citée est à jour : rien à prévisualiser.", "norule": "Aucune règle d’extraction ne nomme ce document : rien n’en est recalculé.",
           "missing": "Ce document n’est pas dans l’archive locale : rien n’est téléchargé d’ici.",
           "st": {"HOLDS": "tient", "FAILS": "échoue"}, "st_other": "non déterminée", "margin": "marge", "v": "version"},
}


def _num(v, lang):
    s = str(v)
    return s.replace(".", ",") if lang == "fr" else s


def _ans(a, t, lang):
    if not a:
        return html.escape(t["st_other"])
    m = a.get("binding_margin")
    return html.escape(f'{t["v"]} {a["version"]} · {t["st"].get(a["status"], t["st_other"])}' + (f' ({t["margin"]} {_num(m, lang)})' if m is not None else ""))


def render(p: dict, lang: str = "en") -> str:
    t = _TXT["fr" if lang == "fr" else "en"]; colon = " : " if lang == "fr" else ": "
    if p["status"] != "CHANGE_PENDING":
        msg = {"NO_CHANGE": t["nochange"], "NO_RULE": t["norule"], "SOURCE_MISSING": t["missing"]}.get(p["status"], t["norule"])
        return f'<section class="evchange" data-state="{html.escape(p["status"])}"><p>{html.escape(msg)}</p></section>'
    snap = p["snapshot"]; out = [f'<section class="evchange" data-state="CHANGE_PENDING"><h2>{html.escape(t["title"])}</h2>',
                                 f'<p>{html.escape(t["doc"])}{colon}{html.escape(p["url"])} · {html.escape(t["avail"] + " " + snap["available_at"]) if snap.get("available_at") else html.escape(t["not_rec"])}</p>',
                                 f'<h3>{html.escape(t["change"])}</h3><ul>']
    for x in (p["predicted"].get("changed") or []):
        out.append(f'<li>{html.escape(str(x.get("unit") or ""))}{colon}{html.escape(_num(x["old"], lang))} → {html.escape(_num(x["new"], lang))} ({html.escape(t["period"])} {html.escape(str(x.get("period") or ""))})</li>')
    out.append(f'</ul><h3>{html.escape(t["aff"])}</h3><table><tr><th></th><th>{html.escape(t["now"])}</th><th>{html.escape(t["after"])}</th></tr>')
    for d in p["affected_drafts"]:
        out.append(f'<tr><td>{html.escape(d["thesis_id"])} — {html.escape(t["rebound"] if d["bound"] else t["notrebound"])}</td><td>{_ans(d["answer_now"], t, lang)}</td>'
                   f'<td>{_ans(d["answer_after_confirmation"], t, lang) if d["bound"] else "—"}</td></tr>')
    out.append(f'</table><h3>{html.escape(t["wd"])}</h3><ul>')
    for x in p["withdrawn_support"] or []:
        out.append(f'<li>{html.escape(x["thesis_id"])}{colon}{html.escape(t["wd_b"] if x["state"] == "WITHDRAWN_ON_CONFIRMATION" else t["wd_n"])} ({html.escape(x["sha256"][:12])}…)</li>')
    if not p["withdrawn_support"]:
        out.append(f'<li>{html.escape(t["none"])}</li>')
    k = p["keeps_pin"]
    out.append(f'</ul><h3>{html.escape(t["keep"])}</h3><p>{html.escape(t["scen"])}{colon}{html.escape(", ".join(k["saved_scenarios"]) or t["none"])} · '
               f'{html.escape(t["boards"])}{colon}{html.escape(", ".join(k["boards"]) or t["none"])}</p><p>{html.escape(t["foot"])}</p></section>')
    return "".join(out)
