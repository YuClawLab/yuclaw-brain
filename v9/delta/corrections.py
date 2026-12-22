"""Evidence correction proposals without rewriting history (V10 R03-11 W1).

A proposal identifies one stored case and thesis version, and a proposed replacement case. Everything shown is COMPUTED from
the two cases; nothing a user or imported file typed is trusted as a classification:

  diff            field-by-field comparison sorted into SOURCE_CITATION (which document says it), WORDING (explanatory prose),
                  METADATA (version bookkeeping) and FINANCIAL (value, unit, entity, metric, period, currency, restriction,
                  effective date, or anything else the engine could read);
  classification  CITATION_ONLY only when no financial field differs, the engine's results are identical, the chronology
                  audit of the proposed case is clean and every replaced citation has a located replacement passage.
                  MATERIAL_CORRECTION when any financial field differs (even if the final answer happens not to change).
                  INCOMPLETE_NO_RELIABLE_SOURCE when a replacement is missing — it can never be promoted as clean evidence.

The old document stays cited as history; its wording is not replaced by a misleadingly identical quote. When the earlier
document states the same amount in other words, both verbatim passages are shown with the draft interpretation that links them.
A later retrieval time and an earlier public availability time are separate fields.

Two choices are shown, neither is made here: keep the record with its warning, or append a corrected draft under a separate
thesis identity. Applying runs only in a workspace marked isolated (research.require_isolated), with a preview token bound
to the exact proposal and result, so a changed proposal invalidates an old preview. Nothing here touches the real desk."""
from __future__ import annotations

import copy
import json
import pathlib
import re
from datetime import datetime, timezone
from decimal import Decimal as D, InvalidOperation
from zoneinfo import ZoneInfo

from v9.delta import chronology as CH, research as R, source_view as SV, stress as S, thesis as T, watch_adapter as WA, workspace as w
from v9.delta.contracts import DeltaRefusal

SCHEMA = "yuclaw.correction-proposal/1"
EXPORT_SCHEMA = "yuclaw.correction-proposal.export/1"
CITATION_ONLY, MATERIAL, INCOMPLETE = "CITATION_ONLY", "MATERIAL_CORRECTION", "INCOMPLETE_NO_RELIABLE_SOURCE"
CITATION_KEYS = {"url", "accession", "available_at", "retrieved_at", "fact_id", "quote", "title", "form", "key", "status", "page", "locator"}
WORDING_KEYS = {"en", "fr", "basis", "note", "summary", "text", "uses", "label", "description", "traded_line"}
META_TOP = {"version", "revision", "case_digest", "built_at", "built_by", "corrections", "supersedes_version"}
ABSENT = object()


def _walk(o, path=""):
    """Leaves of a JSON document; a None leaf is the same as an absent field."""
    if isinstance(o, dict):
        for k, v in o.items():
            yield from _walk(v, f"{path}.{k}" if path else k)
    elif isinstance(o, list):
        if not o:
            yield path, []
        for i, v in enumerate(o):
            yield from _walk(v, f"{path}[{i}]")
    elif o is not None:
        yield path, o


def _field(path):
    return path.rsplit(".", 1)[-1].split("[")[0]


def _kind(path) -> str:
    if path.split(".")[0].split("[")[0] in META_TOP:
        return "METADATA"
    f = _field(path)
    if f in CITATION_KEYS or path.startswith("sources["):
        return "SOURCE_CITATION"
    if f in WORDING_KEYS or "contractual_timeline.not_modelled" in path or path.startswith("limitations") or ".label." in path:
        return "WORDING"
    return "FINANCIAL"


SCALES = {"million": D(1000000), "millions": D(1000000), "thousand": D(1000), "thousands": D(1000), "billion": D(1000000000), "billions": D(1000000000), "units": D(1)}


def _money(value, unit):
    """(currency, exact amount) for a value such as 200 'USD_million'; None when the unit is not a known money scale."""
    m = re.fullmatch(r"([A-Z]{3})[_ ]?(million|millions|thousand|thousands|billion|billions|units)?", str(unit or ""))
    if not m or value is None:
        return None
    try:
        return m.group(1), D(str(value).replace(",", "")) * SCALES[m.group(2) or "units"]
    except (InvalidOperation, ValueError):
        return None


def compare_cases(old: dict, new: dict) -> dict:
    """Every leaf that differs, by kind. `financial` is what could change meaning; nothing else can flip it.

    A unit change is compared as money, exactly: inside one citation, 200 USD_million and 200000 USD_thousand are the same
    amount (UNIT_RESTATED_SAME_AMOUNT, surfaced separately, not silently equal); 200 USD_thousand against 200 USD_million is a
    FINANCIAL change. A unit label on a citation that carries no value states no amount (UNIT_LABEL_NO_VALUE)."""
    a, b = dict(_walk(old)), dict(_walk(new)); rows = []
    for p in sorted(set(a) | set(b)):
        if a.get(p, ABSENT) != b.get(p, ABSENT):
            rows.append({"path": p, "field": _field(p), "kind": _kind(p), "old": a.get(p), "new": b.get(p)})
    for r in rows:                                      # value/unit pairs of one citation block are judged together
        parent = r["path"].rsplit(".", 1)[0] if "." in r["path"] else ""
        if r["kind"] != "FINANCIAL" or r["field"] not in ("value", "unit") or not parent:
            continue
        na, nb = _node(old, parent), _node(new, parent)
        if not (isinstance(na, dict) and isinstance(nb, dict) and (na.get("quote") or nb.get("quote") or na.get("url") or nb.get("url"))):
            continue
        if na.get("value") is None and nb.get("value") is None:
            r["kind"] = "UNIT_LABEL_NO_VALUE"; continue
        ma, mb = _money(na.get("value"), na.get("unit")), _money(nb.get("value"), nb.get("unit"))
        if ma is not None and ma == mb:
            r["kind"] = "UNIT_RESTATED_SAME_AMOUNT"; r["same_amount"] = {"currency": ma[0], "amount": w.s(ma[1])}
    return {"rows": rows, "counts": {k: sum(1 for r in rows if r["kind"] == k) for k in ("FINANCIAL", "UNIT_RESTATED_SAME_AMOUNT", "UNIT_LABEL_NO_VALUE", "SOURCE_CITATION", "WORDING", "METADATA")},
            "financial": [r for r in rows if r["kind"] == "FINANCIAL"], "restated": [r for r in rows if r["kind"] in ("UNIT_RESTATED_SAME_AMOUNT", "UNIT_LABEL_NO_VALUE")]}


def _result(spec, case):
    a = T.engine_assumptions(spec); ev = T.evaluate(spec, case, a); sm = S.summary(spec, case, ev, a)
    return {"status": ev["status"], "periods": [{k: r.get(k) for k in ("period", "value", "margin", "holds")} for r in ev["periods"]], "first_failure": ev["first_failure"],
            "binding_period": ev["binding_period"], "binding_margin": ev["binding_margin"], "terminal": (sm.get("terminal") or {}).get("margin")}


def _node(case, path):
    cur = case
    for part in path.replace("]", "").replace("[", ".").split("."):
        if part == "":
            continue
        try:
            cur = cur[int(part)] if part.isdecimal() else cur[part]
        except (KeyError, IndexError, TypeError):
            return None
    return cur


def _source_row(n):
    return {k: (n or {}).get(k) for k in ("url", "fact_id", "quote", "value", "unit", "available_at", "retrieved_at", "title", "accession")} if isinstance(n, dict) else None


def filing_acceptance(desk, url: str) -> str | None:
    """The EDGAR acceptance time printed on the ARCHIVED filing index of the same accession, as UTC; None when not archived.
    EDGAR prints US Eastern time; the conversion uses the IANA rule for that date. A retrieval time is never substituted."""
    m = re.search(r"/edgar/data/\d+/(\d{18})/", url or "")
    if not m:
        return None
    acc = m.group(1); idx = f"{acc[:10]}-{acc[10:12]}-{acc[12:]}-index.htm"; base = url[:url.index(acc) + len(acc)]
    for s_ in sorted(WA.all_snapshots(f"{base}/{idx}", SV.roots(desk)), key=lambda x: x["sha256"]):
        t = pathlib.Path(s_["path"]).read_bytes().decode("utf-8", "replace")
        am = re.search(r">\s*Accepted\s*<.*?(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})", t, re.S)
        if am:
            dt = datetime.strptime(am.group(1), "%Y-%m-%d %H:%M:%S").replace(tzinfo=ZoneInfo("America/New_York"))
            return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return None


def _archived(desk, src) -> dict:
    """Verify one cited source against the archive: identity (bytes held), availability evidence, and the exact passage."""
    if not src or not src.get("url"):
        return {"status": "NO_SOURCE"}
    if desk is None:
        return {"status": "NOT_CHECKED_NO_ARCHIVE"}
    ref = SV.reference(desk, src["url"], src.get("quote"))
    if ref["status"] == "SOURCE_PENDING":
        return {"status": "SOURCE_NOT_ARCHIVED"}
    if ref["status"] != "ARCHIVED":                                          # several versions and no pin, or a pin whose bytes are absent: nothing is treated as confirmed
        return {"status": ref["status"], "candidates": ref.get("candidates"), "passage": "NOT_ATTEMPTED_UNPINNED"}
    cited = src.get("available_at"); log_av = ref.get("available_at"); idx_av = filing_acceptance(desk, src["url"])
    av = idx_av or log_av
    kind = "CONFIRMED_BY_ARCHIVED_FILING_INDEX" if idx_av and idx_av == cited else ("CONFIRMED_BY_FETCH_LOG" if log_av and log_av == cited else ("ARCHIVED_RECORD_DISAGREES" if av else "STATED_BY_CITING_RECORD_ONLY"))
    return {"status": "ARCHIVED", "sha256": ref["sha256"], "retrieved_at": ref["retrieved_at"], "archived_available_at": av, "availability": kind,
            "passage": (ref.get("location") or {}).get("status", "NO_QUOTE_STORED"), "char_start": (ref.get("location") or {}).get("char_start")}


def _value_comparison(va, ua, vb, ub) -> str:
    """Amounts compared as money when both units are known: equal digits in different scales are not the same value."""
    if va is None and vb is None:
        return "NO_VALUE_FIELD"
    ma, mb = _money(va, ua), _money(vb, ub)
    if ma is not None and mb is not None:
        return "VALUE_DIFFERS" if ma != mb else ("SAME_VALUE" if ua == ub else "SAME_AMOUNT_DIFFERENT_UNIT")
    return "SAME_VALUE" if va == vb and ua == ub else "VALUE_DIFFERS"


def citation_rows(old_case, new_case, notes: dict, desk=None) -> list[dict]:
    """One row for each citation of the OLD case that the chronology audit flags, with its proposed replacement."""
    audit = CH.case_cutoff_audit(old_case); rows = []
    for v in audit["violations"]:
        o, n = _node(old_case, v["path"]), _node(new_case, v["path"])
        os_, ns_ = _source_row(o), _source_row(n)
        same_doc = bool(n) and n.get("url") == o.get("url")
        late = bool(n) and n.get("available_at") and CH.case_cutoff_audit({"information_cutoff": CH.cutoff_as_given(old_case) or audit["cutoff"], "x": {"available_at": n["available_at"]}})["status"] != "CLEAN"   # IR42-204: the cutoff as given
        va, vb = (o or {}).get("value"), (n or {}).get("value")
        rows.append({"path": v["path"], "old": os_, "proposed": ns_, "old_archive": _archived(desk, os_), "proposed_archive": _archived(desk, ns_),
                     "value_comparison": _value_comparison(va, (o or {}).get("unit"), vb, (n or {}).get("unit")),
                     "wording": "NO_QUOTATION" if not (os_ or {}).get("quote") and not (ns_ or {}).get("quote") else ("IDENTICAL" if (os_ or {}).get("quote") == (ns_ or {}).get("quote") else "DIFFERENT_WORDS_SHOWN_BOTH"),
                     "replacement_state": "NO_REPLACEMENT" if not n or not n.get("url") else ("STILL_CITES_SAME_DOCUMENT" if same_doc else ("REPLACEMENT_AFTER_CUTOFF" if late else "REPLACEMENT_BEFORE_CUTOFF")),
                     "draft_interpretation": notes.get(v["path"])})
    return rows


def classify(rows: list, diff: dict, res_old, res_new, audit_new, *, computable=True) -> dict:
    reasons = []
    needs_passage = lambda r: not r["path"].startswith("sources[")               # a document-list row names a document; it quotes nothing
    unresolved = [r["path"] for r in rows if r["replacement_state"] != "REPLACEMENT_BEFORE_CUTOFF" or r["proposed_archive"].get("status") == "SOURCE_NOT_ARCHIVED" or r["proposed_archive"].get("availability") == "ARCHIVED_RECORD_DISAGREES"
                  or (needs_passage(r) and r["proposed_archive"].get("status") == "ARCHIVED" and r["proposed_archive"].get("passage") not in ("EXACT", "EXACT_SELECTED"))]
    if audit_new["status"] != "CLEAN":
        reasons.append(f"the proposed case still cites {len(audit_new['violations'])} source(s) after its information cutoff")
    if unresolved:
        reasons.append(f"{len(unresolved)} citation(s) have no located replacement published by the cutoff")
    if diff["financial"]:
        reasons.append(f"{len(diff['financial'])} financial field(s) differ")
    elif not computable:
        reasons.append("the engine could not evaluate one of the two cases")
    elif res_old != res_new:
        reasons.append("the engine result differs although no financial field differs")
    if diff["financial"] or (computable and res_old != res_new):
        label = MATERIAL
    elif unresolved or audit_new["status"] != "CLEAN" or not computable:
        label = INCOMPLETE
    else:
        label = CITATION_ONLY
    return {"label": label, "reasons": reasons, "unresolved_citations": unresolved, "promotable_as_clean_evidence": label != INCOMPLETE and not unresolved and audit_new["status"] == "CLEAN",
            "financial_results_equal": res_old == res_new if computable else None, "note": "computed from the two cases; a typed label is never trusted"}


def later_than_latest(old_case, new_case, latest_case) -> bool:
    """Would appending this as the newest version of the same thesis make an older information set current?"""
    cut = lambda c: str(c.get("information_cutoff") or c.get("as_of") or "")
    return bool(latest_case) and cut(new_case) < cut(latest_case)


def references_to(desk, thesis_id: str, version: int) -> dict:
    """Records that point at the existing thesis version. Reported, never redirected."""
    from v9.delta import changes as C, notebook as N, review_ws as RW
    nst = N.NotebookStore(desk.root / "notebooks")
    nbs = [i for i in nst.ids() if thesis_id in (nst.get(i).get("bindings") or {})]
    scs = [r["scenario_id"] for r in RW.ScenarioStore(desk.root / "review").records() if r["thesis"]["id"] == thesis_id and r["thesis"]["version"] == version]
    cards = [r["card_id"] for r in C.ChangeStore(desk.root / "changes").records() if r["card"]["thesis_id"] == thesis_id]
    return {"notebooks": nbs, "scenarios": scs, "change_cards": cards, "note": "these keep pointing at the original record; nothing is redirected"}


def build(desk, *, thesis_id: str, thesis_version: int, new_case: dict, reason: str, notes: dict | None = None, declared_label: str | None = None) -> dict:
    """The proposal body. Writes nothing: a preview can be built at any time."""
    from v9.delta import thesis_view as TV
    st = TV.store_for(desk); rec = st.get(thesis_id, thesis_version); spec = rec["spec"]; old_case = st.case(spec["case"]["digest"])
    return compute(spec, old_case, new_case, thesis_id=thesis_id, thesis_version=thesis_version, reason=reason, notes=notes, declared_label=declared_label, desk=desk,
                   latest_case=st.case(st.get(thesis_id)["spec"]["case"]["digest"]))


def compute(spec, old_case, new_case, *, thesis_id, thesis_version, reason, notes=None, declared_label=None, desk=None, latest_case=None) -> dict:
    notes = notes or {}; old_d, new_d = w.digest(old_case), w.digest(new_case)
    if old_d == new_d:
        raise DeltaRefusal("CORRECTION_EMPTY", "the proposed case is identical to the stored case; there is nothing to propose")
    if old_case.get("entity") != new_case.get("entity"):
        raise DeltaRefusal("CORRECTION_ENTITY", f"a correction stays on one entity ({old_case.get('entity')} → {new_case.get('entity')}); a different entity is a new case")
    audit_old, audit_new = CH.case_cutoff_audit(old_case), CH.case_cutoff_audit(new_case)
    diff = compare_cases(old_case, new_case); rows = citation_rows(old_case, new_case, notes, desk)
    try:
        res_old, res_new = _result(spec, old_case), _result(spec, new_case); computable = True
    except DeltaRefusal as exc:
        res_old, res_new, computable = None, {"refused": str(exc)}, False
    cls = classify(rows, diff, res_old, res_new, audit_new, computable=computable)
    body = {"schema": SCHEMA, "status": "DRAFT_PROPOSAL_NOT_APPLIED", "thesis_id": thesis_id, "thesis_version": thesis_version, "spec_digest": spec["spec_digest"], "entity": spec["entity"],
            "old_case": {"digest": old_d, "version": old_case.get("version"), "as_of": old_case.get("as_of")},
            "new_case": {"digest": new_d, "version": new_case.get("version"), "as_of": new_case.get("as_of")},
            "information_cutoff": audit_old["cutoff"], "reason": R.clean_text(reason, 1000), "citations": rows, "diff_counts": diff["counts"], "financial_changes": diff["financial"], "restated_representation": diff["restated"],
            "wording_changes": [{k: r[k] for k in ("path", "old", "new")} for r in diff["rows"] if r["kind"] == "WORDING"],
            "metadata_changes": [r["path"] for r in diff["rows"] if r["kind"] == "METADATA"],
            "audit": {"old": audit_old, "new": audit_new}, "results": {"old": res_old, "new": res_new, "computable": computable}, "classification": cls,
            "declared_label": declared_label, "label_mismatch": bool(declared_label and declared_label != cls["label"]),
            "append_flag": {"would_make_older_information_latest": later_than_latest(old_case, new_case, latest_case),
                            "detail": "appending to the existing thesis id would make this older information set its latest version" if later_than_latest(old_case, new_case, latest_case) else None},
            "owner_choice": "PENDING", "applied": False}
    body["proposal_digest"] = w.digest({k: v for k, v in body.items() if k != "proposal_digest"})
    return body


def preview_token(body: dict, option: str, new_thesis_id: str) -> str:
    """Binds a demonstrated application to one exact proposal, option and identity. It is an isolation check, not an approval."""
    return w.digest({"proposal": body["proposal_digest"], "option": option, "new_thesis_id": new_thesis_id, "results": body["results"]})


def apply_separate_thesis(desk, body: dict, new_case: dict, *, new_thesis_id: str, token: str) -> dict:
    """Demonstration only (isolated workspace): append the corrected draft under a separate thesis id. The original record,
    its case, its warning and every reference stay exactly as they were."""
    from v9.delta import thesis_view as TV
    R.require_isolated(desk.root, "applying a correction proposal")
    if body["classification"]["label"] == INCOMPLETE:
        raise DeltaRefusal("CORRECTION_INCOMPLETE", "this proposal has no reliable replacement source; it cannot be applied as clean evidence")
    if token != preview_token(body, "APPEND_SEPARATE_THESIS", new_thesis_id):
        raise DeltaRefusal("CORRECTION_PREVIEW_STALE", "this preview no longer matches the proposal; open a fresh preview")
    st = TV.store_for(desk)
    if new_thesis_id in st.ids():
        raise DeltaRefusal("CORRECTION_IDENTITY", f"{new_thesis_id} already exists; a separate identity must be new")
    rec = st.get(body["thesis_id"], body["thesis_version"]); spec = copy.deepcopy(rec["spec"])
    if w.digest(new_case) != body["new_case"]["digest"]:
        raise DeltaRefusal("CORRECTION_PREVIEW_STALE", "the proposed case does not match the proposal digest")
    st.save_case(new_case)
    spec.pop("parent_digest", None)
    spec["case"] = {**{k: v for k, v in spec["case"].items() if k not in ("version", "digest", "as_of", "file")}, "entity": new_case.get("entity"), "version": new_case.get("version"), "digest": w.digest(new_case), "as_of": new_case.get("as_of")}
    spec["status"] = "DRAFT"; spec["correction_of"] = {"thesis_id": body["thesis_id"], "version": body["thesis_version"], "proposal_digest": body["proposal_digest"]}
    spec.pop("spec_digest", None); spec["version"] = 1
    T.validate(spec, new_case)
    saved = st.save(spec, thesis_id=new_thesis_id, note=f"corrected draft of {body['thesis_id']} v{body['thesis_version']} (not owner-accepted)")
    return {"new_thesis_id": new_thesis_id, "version": saved["version"], "spec_digest": saved["spec_digest"], "original_unchanged": st.get(body["thesis_id"], body["thesis_version"])["spec"]["spec_digest"] == rec["spec"]["spec_digest"],
            "owner_acceptance": "NOT_GRANTED"}


def export_blob(desk_or_none, record: dict, history: list, old_case: dict, new_case: dict, spec: dict) -> dict:
    """Everything needed to recompute the classification elsewhere. Contains no local path and no archive bytes."""
    keep = lambda r: {k: r.get(k) for k in ("id", "revision", "parent_revision", "supersedes", "created_at", "record_digest", "name")}
    return {"schema": EXPORT_SCHEMA, "record": keep(record), "history": [keep(h) for h in history], "body": record["body"], "old_case": old_case, "new_case": new_case, "spec": spec,
            "rights": "reference only: short quotations stay inside the cases; archived documents are not redistributed", "authority": "NONE — a draft proposal carries no approval"}


def replay_export(blob: dict) -> dict:
    """Recompute the proposal from the exported cases alone (no archive, no desk) and compare it with what was exported."""
    if blob.get("schema") != EXPORT_SCHEMA:
        raise DeltaRefusal("CORRECTION_EXPORT", f"unsupported export schema {blob.get('schema')!r}")
    bad = R.authority_fields({k: blob.get(k) for k in ("body", "record", "history")})
    if bad:
        raise DeltaRefusal("CORRECTION_AUTHORITY_REFUSED", f"authority-like fields in a proposal export: {bad[:5]}")
    b = blob["body"]; digests_ok = w.digest(blob["old_case"]) == b["old_case"]["digest"] and w.digest(blob["new_case"]) == b["new_case"]["digest"]
    notes = {r["path"]: r.get("draft_interpretation") for r in b["citations"] if r.get("draft_interpretation")}
    again = compute(blob["spec"], blob["old_case"], blob["new_case"], thesis_id=b["thesis_id"], thesis_version=b["thesis_version"], reason=b["reason"], notes=notes, declared_label=b.get("declared_label"))
    same_rows = [(r["path"], r["replacement_state"], r["value_comparison"]) for r in again["citations"]] == [(r["path"], r["replacement_state"], r["value_comparison"]) for r in b["citations"]]
    return {"status": "REPRODUCED" if digests_ok and same_rows and again["results"] == b["results"] and again["audit"] == b["audit"] and again["diff_counts"] == b["diff_counts"] else "NOT_REPRODUCED",
            "digests_ok": digests_ok, "classification": again["classification"]["label"], "exported_classification": b["classification"]["label"], "citation_rows": len(again["citations"]),
            "source_locations": "NOT_RECHECKED — archived documents are not in the export; recorded archive states are shown as exported",
            "unresolved_citations": b["classification"]["unresolved_citations"], "history_revisions": [h["revision"] for h in blob["history"]], "authority": "NONE"}


# ---------------------------------------------------------------- prepared proposal files (engineering artifacts, read-only)
def prepared_dir(desk) -> pathlib.Path:
    return desk.root.resolve().parent / "v10" / "corrections"


def prepared(desk) -> list[dict]:
    """Prepared proposals beside the desk (never inside it). Each is recomputed on display; nothing in a file is trusted."""
    d = prepared_dir(desk); out = []
    for p in sorted(d.glob("*.json")) if d.is_dir() else []:
        try:
            doc = json.loads(p.read_text())
        except ValueError:
            continue
        if doc.get("schema") == "yuclaw.correction-prepared/1":
            out.append(dict(doc, _file=p.name))
    return out
