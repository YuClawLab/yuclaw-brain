"""Proposed source bindings and arrival simulation (V10 R03-11 W5). "If I obtain the requested document, which draft will it
affect, and why was this watch finding not linked?"

A binding proposal is engineering configuration about one exact document and one engine input. It names the issuer, the exact
source URL, document class, target metric, unit, scale, currency, observation date, availability, the target thesis and case
path, and the compatible case. A ticker, title or keyword never activates anything; no field can carry code. The dry run runs
the REAL importer in a throwaway copy of the desk, so preview and application cannot differ. It writes nothing to the desk, and
application runs only in a workspace marked isolated, with a token bound to the exact proposal and the predicted outcome.

Report inspection reads delivered watch reports as inert data, finding by finding: one malformed finding never hides the rest.
Delivered, parsed, linked as a note, simulated as input and used in a draft are separate, computed states."""
from __future__ import annotations

import copy
import hashlib
import json
import os
import pathlib
import re
import shutil
import tempfile

from v9.delta import research as R, thesis as T, watch_adapter as WA, watch_intake as WI, workspace as w
from v9.delta.contracts import DeltaRefusal

SCHEMA = "yuclaw.binding-proposal/1"
RULE_VERSION = 1
REQUIRED = ("entity", "source_url", "document_class", "metric", "unit", "scale", "currency", "observation", "measure", "available_at", "target_thesis", "target_path", "case_as_of", "pattern")
SUCCESSOR_KINDS = ("NEW_FILING_VERSION", "REDIRECT", "UNCERTAIN")
MAX_PATTERN = 200


def validate(p: dict) -> list[str]:
    """Reasons a proposal cannot be considered. Identity and meaning must be explicit."""
    problems = []
    if p.get("schema") != SCHEMA:
        problems.append("not a binding proposal")
    for k in REQUIRED:
        if not str(p.get(k) or "").strip():
            problems.append(f"{k}: required")
    bad = sorted({path for path, k in WA._keys(p) if k.lower() in WA.FORBIDDEN_KEYS})
    if bad:
        problems.append(f"executable or authority-like fields are not accepted: {bad}")
    url = str(p.get("source_url") or "")
    if url and not url.startswith("https://"):
        problems.append("source_url: an exact https document address is required (a ticker, title or keyword cannot activate a binding)")
    pat = str(p.get("pattern") or "")
    if len(pat) > MAX_PATTERN:
        problems.append(f"pattern: at most {MAX_PATTERN} characters")
    else:
        try:
            comp = re.compile(pat)
            if comp.groups != 1:
                problems.append("pattern: exactly one capture group is required")
        except re.error as exc:
            problems.append(f"pattern: not a valid expression ({exc})")
    if re.search(r"\(\.\*|\(\.\+|\)\+\)|\*\*|\(\?[<=!]", pat):
        problems.append("pattern: nested or unbounded forms are not accepted")
    if p.get("measure") not in WA.MEASURES:
        problems.append(f"measure: one of {WA.MEASURES}")
    if p.get("successor_of") and p["successor_of"].get("kind") not in SUCCESSOR_KINDS:
        problems.append(f"successor_of.kind: one of {SUCCESSOR_KINDS}")
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", str(p.get("available_at") or "")):
        problems.append("available_at: an ISO timestamp is required (never inferred from a retrieval time)")
    return problems


def to_rule(p: dict) -> dict:
    field = {"path": p["target_path"], "pattern": p["pattern"], "unit": p["unit"], "scale": p["scale"], "period": f'POINT {p["observation"]}' if p["measure"] == "POINT_IN_TIME" else p["observation"], "metric": p["metric"], "measure": p["measure"], "observation": p["observation"], "recompute": "DRAFT"}
    if p.get("spec_path"):
        field["spec_path"] = p["spec_path"]
    return {"rule_id": f'PROPOSED-{hashlib.sha256(p["source_url"].encode()).hexdigest()[:10]}', "version": RULE_VERSION, "entity": p["entity"], "thesis_ids": [p["target_thesis"]], "source_url": p["source_url"], "document_family": p["document_class"], "title": p.get("title") or p["document_class"], "case_as_of": p["case_as_of"], "available_at": p["available_at"], "fields": [field]}


def identity_checks(desk, p: dict) -> list[dict]:
    """Static checks, pass/fail/info, each naming what it looked at."""
    from v9.delta import thesis_view as TV
    st = TV.store_for(desk); out = []
    add = lambda c, s_, d: out.append({"check": c, "state": s_, "detail": d})
    try:
        rec = st.get(p["target_thesis"])
    except DeltaRefusal:
        add("target_thesis", "FAIL", f"{p['target_thesis']} is not a recorded thesis"); return out
    spec = rec["spec"]; case = st.case(spec["case"]["digest"])
    add("entity", "PASS" if spec["entity"] == p["entity"] else "FAIL", f"thesis entity {spec['entity']} vs proposed {p['entity']}")
    add("case_as_of", "PASS" if str(case.get("as_of")) == p["case_as_of"] else "FAIL", f"current case as of {case.get('as_of')} vs proposed {p['case_as_of']}")
    ccy, _u = T.case_unit(case)
    add("currency", "PASS" if ccy == p["currency"] else "FAIL", f"case {ccy} vs proposed {p['currency']}")
    field = {"path": p["target_path"], "unit": p["unit"], "scale": p["scale"], "observation": p["observation"], "measure": p["measure"], "period": p["observation"]}
    why = WA.unit_problem(field, case); add("unit_and_scale", "PASS" if why is None else "FAIL", why or f"{p['unit']} × {p['scale']} matches {case.get('unit')}")
    why = WA.observation_problem(field, case); add("observation", "PASS" if why is None else "FAIL", why or f"observation {p['observation']}")
    target = WA._get(case, p["target_path"]) if _path_ok(case, p["target_path"]) else None
    add("target_path", "PASS" if target is not None else "FAIL", f"{p['target_path']} = {target}" if target is not None else f"{p['target_path']} does not exist in this case")
    cut = str(case.get("information_cutoff") or case.get("as_of") or "")
    add("chronology", "INFO", f"available {p['available_at']}; the current case cutoff is {cut}. A later document opens a new information set, it does not correct the old one.")
    out[-1].update(cutoff=cut, available_at=p["available_at"])
    existing = next((r for r in WA.rules(desk.root) if r["source_url"] == p["source_url"]), None)
    if existing:
        add("rule_exists", "FAIL", f'{existing["rule_id"]} already names this exact document; the existing binding is kept')
    if p.get("successor_of"):
        add("successor", "INFO", f"successor of {p['successor_of'].get('url')} ({p['successor_of'].get('kind')}): the older binding stays; similarity never implies succession")
    return out


def _path_ok(case, path):
    try:
        return WA._get(case, path) is not None
    except (KeyError, IndexError, ValueError, TypeError):
        return False


def _sim_report(url: str, finding_id: str) -> tuple[bytes, str]:
    body = {"schema": WI.REPORT_SCHEMA, "observed_at": "2026-11-08T00:00:00Z", "findings": [{"id": finding_id, "source": url, "fact": "simulated arrival of the document named by this proposal", "decision": "WATCH"}]}
    b = json.dumps(body, sort_keys=True).encode()
    return b, hashlib.sha256(b).hexdigest()


def _outcome(res: dict) -> dict:
    f = (res["reports"][0].get("findings") or [{}])[0]
    o = {"state": f.get("state"), "reason": f.get("reason"), "drafts": [{k: d.get(k) for k in ("thesis_id", "state", "status", "new_version", "card_id", "kind") if d.get(k) is not None} for d in f.get("drafts", [])], "changed": f.get("changed"), "candidate_facts": f.get("candidate_facts"), "rule_id": f.get("rule_id")}
    if f.get("reason_code"):                                                   # R03-44 ye (XA-INT-UNITREPEAT): only when present, so other previews keep their token
        o.update(reason_code=f["reason_code"], unit_contexts=f.get("unit_contexts"), declared_unit=f.get("declared_unit"))
    return o


def _roots(desk) -> list:
    """R03-43 xf3 (IR43-S3-03): the ONE list of evidence roots the preview, the simulation and the apply step read: the importer's own
    (desk/changes/watch_config.json evidence_roots, resolved against THIS desk; default ../v10/sources). Before, the preview also searched the
    default folder when other roots were configured, and the simulation's copied desk resolved a relative root to a folder that does not exist."""
    return list(WA.config(desk.root)["evidence_roots"])


def _simulate(desk, p: dict) -> dict:
    """The real importer in a throwaway copy of this desk. Nothing here touches the desk being viewed."""
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="yuclaw-binding-sim-"))
    try:
        shutil.copytree(desk.root, tmp / "desk", ignore=shutil.ignore_patterns("__pycache__", ".*.lock"))
        vsrc = desk.root.resolve().parent / "v10" / "sources"
        if vsrc.exists():
            (tmp / "v10").mkdir(); (tmp / "v10" / "sources").symlink_to(vsrc)
        _append_rule(tmp / "desk", to_rule(p))
        inbox = tmp / "inbox"; inbox.mkdir(); b, sha = _sim_report(p["source_url"], "binding-simulation"); (inbox / f"report-{sha}.json").write_bytes(b)
        res = WA.import_reports(tmp / "desk", inbox=inbox, receipts=tmp / "rc", roots=_roots(desk), offline=False, hold=False)     # R03-43 xf3: the same roots; R03-49 wr: the binding's own preview
        before = {i: TV_get(tmp / "desk", i) for i in _theses(tmp / "desk")}
        out = _outcome(res)
        return {"outcome": out, "after_thesis_versions": {i: v for i, v in before.items()}, "consequences": _consequences(desk.root, tmp / "desk", res)}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _consequences(desk_root, sim_root, res) -> list:
    """R03-27 W04 d: for each thesis the simulated arrival would give a new draft version, the result now (this desk) and the result of
    that draft (throwaway copy), both computed by the engine. Read-only on this desk; the draft itself is discarded with the copy."""
    out = []; f = (res["reports"][0].get("findings") or [{}])[0]
    for d in f.get("drafts") or []:
        if d.get("status") != "NEW_DRAFT" or not d.get("thesis_id"):
            continue
        def ev(root, version=None):
            st = T.ThesisStore(pathlib.Path(root) / "theses"); rec = st.get(d["thesis_id"], version); spec = rec["spec"]; case = st.case(spec["case"]["digest"])
            r = T.evaluate(spec, case, T.engine_assumptions(spec))
            return {"version": rec["version"], "status": r["status"], "binding_period": r.get("binding_period"), "binding_margin": r.get("binding_margin")}
        try:
            out.append({"thesis_id": d["thesis_id"], "now": ev(desk_root), "after_arrival": ev(sim_root, d.get("thesis_version"))})
        except DeltaRefusal as exc:
            out.append({"thesis_id": d["thesis_id"], "refused": f"{exc.code}: {exc}"})
    return out


def TV_get(desk_root, tid):
    return T.ThesisStore(pathlib.Path(desk_root) / "theses").get(tid)["version"]


def _theses(desk_root):
    return T.ThesisStore(pathlib.Path(desk_root) / "theses").ids()


def _append_rule(desk_root, rule):
    f = pathlib.Path(desk_root) / "changes" / "source_rules.json"; doc = json.loads(f.read_text()) if f.exists() else {"schema": WA.RULES_SCHEMA_V2, "rules": []}
    if doc["schema"] != WA.RULES_SCHEMA_V2:
        doc = {"schema": WA.RULES_SCHEMA_V2, "rules": [dict(r, version=r.get("version", 1)) for r in doc["rules"]]}
    if any(r["source_url"] == rule["source_url"] for r in doc["rules"]):
        raise DeltaRefusal("BINDING_EXISTS", "a rule already names this exact document; the existing binding is kept")
    doc["rules"].append(rule); WA.validate_rules(doc); f.parent.mkdir(parents=True, exist_ok=True); f.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n")


def affected(desk, p: dict) -> dict:
    """Exactly what a successful application would touch, and what stays. Reads only."""
    from v9.delta import review_ws as RW, thesis_view as TV
    st = TV.store_for(desk); d0 = st.get(p["target_thesis"])["spec"]["case"]["digest"]
    drafts = [{"thesis_id": i, "version": st.get(i)["version"], "binds_rule": i == p["target_thesis"]} for i in st.ids() if st.get(i)["spec"]["case"]["digest"] == d0]
    scs = [r["scenario_id"] for r in RW.ScenarioStore(desk.root / "review").records() if r["thesis"]["id"] == p["target_thesis"]]
    boards = [r["id"] for r in R.ResearchStore(desk.root).records("BOARD") if any(c.get("thesis_id") == p["target_thesis"] for c in r["body"].get("columns", []))]
    return {"gets_new_draft_version": [d["thesis_id"] for d in drafts if d["binds_rule"]], "same_case_not_rebound": [d["thesis_id"] for d in drafts if not d["binds_rule"]], "saved_scenarios_keep_their_pin": scs, "boards_keep_their_pin": boards,
            "note": "drafts bound to the same case but not named by the rule stay as they are; a newer version may be offered later through an explicit rebase"}


def dry_run(desk, p: dict) -> dict:
    prob = validate(p)
    if prob:
        return {"schema": SCHEMA + "#dry-run", "status": "REFUSED", "problems": prob}
    checks = identity_checks(desk, p)
    failed = [c for c in checks if c["state"] == "FAIL"]
    if failed:
        return {"schema": SCHEMA + "#dry-run", "status": "REFUSED", "problems": [f'{c["check"]}: {c["detail"]}' for c in failed], "checks": checks}
    roots = _roots(desk); snap = WA.locate_snapshot(p["source_url"], roots)       # R03-43 xf3 (IR43-S3-03): the importer's roots, not source_view.roots
    if snap is None:
        return {"schema": SCHEMA + "#dry-run", "status": "SOURCE_MISSING", "checks": checks, "source_request": {"document": p["source_url"], "document_class": p["document_class"], "entity": p["entity"], "metric": p["metric"], "observation": p["observation"], "note": "this document is not in the local archive; nothing is fetched from here"}, "affected": affected(desk, p), "writes": "NONE"}
    try:                                                                        # R03-43 xf1 (IR43-S1-07): other bytes already known at this address
        st_ = T.ThesisStore(desk.root / "theses"); case_ = st_.case(st_.get(p["target_thesis"])["spec"]["case"]["digest"])
    except (DeltaRefusal, OSError, ValueError, KeyError, TypeError):
        case_ = None
    earlier = WA.earlier_versions(p["source_url"], roots, snap, case_, desk_root=desk.root)      # R03-44 yf: recorded publication address too
    for c_ in checks:                                                           # R03-42 we: new disclosure or correction, decided as the importer decides it
        if c_["check"] == "chronology":                                         # (the snapshot's availability first, else the proposal's; compared with the cutoff)
            c_["available_at"] = WA.snapshot_available_at(desk.root, snap, p["available_at"], earlier=earlier)     # R03-43 xa: the importer's own rule (IR42-09; never before the bytes' publication)
            if c_["available_at"] is None:                                      # R03-43 xf1: a revision at the same address with no time of its own: not established
                c_["after_cutoff"] = None; c_["relation"] = "AVAILABILITY_NOT_RECORDED"; c_["earlier_versions"] = earlier
                c_["detail"] = (f"document {snap['sha256'][:12]}: available — not recorded for these bytes (other bytes were known at this address); the current case cutoff is {c_['cutoff']}. "
                                "A later document opens a new information set, it does not correct the old one.")
                continue
            c_["detail"] = (f"document {snap['sha256'][:12]}: available {c_['available_at']}; the current case cutoff is {c_['cutoff']}. "     # R03-43 xf2 (XQ-OBS-01): the time
                            "A later document opens a new information set, it does not correct the old one.")                                # the save uses, not the typed one
            c_["after_cutoff"] = WA.revision_kind(c_["available_at"], {"information_cutoff": c_["cutoff"]}) == "NEW_DISCLOSURE"; c_["relation"] = WA.cutoff_relation(c_["available_at"], c_["cutoff"])
    sim = _simulate(desk, p)
    aff = affected(desk, p)                                                     # R03-44 yf (XA-INT-ALTURL): "gets a new draft version" is what the real importer
    if sim["outcome"].get("state") != "COMPUTED_DRAFT" or not any(d_.get("status") == "NEW_DRAFT" for d_ in sim["outcome"].get("drafts") or []):   # predicted, not the
        aff = dict(aff, gets_new_draft_version=[], no_new_draft_because=sim["outcome"].get("state"))                                                 # rule's target alone
    body = {"schema": SCHEMA + "#dry-run", "status": "PREDICTED", "checks": checks, "predicted": sim["outcome"], "affected": aff, "snapshot": {k: snap[k] for k in ("sha256", "retrieved_at", "available_at")}, "writes": "NONE",
            "consequences": sim.get("consequences") or []}
    chron = next((c_ for c_ in checks if c_["check"] == "chronology"), {})          # R03-43 xa: the token also binds WHICH bytes and which availability were
    body["preview_digest"] = w.digest({"proposal": w.digest(p), "predicted": sim["outcome"], "snapshot": snap["sha256"], "available_at": chron.get("available_at")})   # previewed (same value, other bytes = stale)
    return body


def apply_isolated(desk, p: dict, token: str) -> dict:
    """Demonstration only. The proposal is applied in a marked isolated workspace and the result must match the preview."""
    R.require_isolated(desk.root, "applying a binding proposal")
    prob = validate(p)
    if prob:
        raise DeltaRefusal("BINDING", "; ".join(prob))
    preview = dry_run(desk, p)
    if preview.get("preview_digest") != token:
        raise DeltaRefusal("BINDING_PREVIEW_STALE", "this preview no longer matches; open a fresh dry run")
    roots = _roots(desk); now = WA.locate_snapshot(p["source_url"], roots)       # R03-43 xf3 (IR43-S3-03): the bytes the import would record are the
    if (now or {}).get("sha256") != (preview.get("snapshot") or {}).get("sha256"):  # previewed bytes, read from the same roots, or nothing is written
        raise DeltaRefusal("BINDING_PREVIEW_STALE", "the document the apply step would record is not the one this preview read; nothing was written; open a fresh dry run")
    st = T.ThesisStore(desk.root / "theses"); before = {i: (st.get(i)["version"], st.get(i)["spec_digest"]) for i in st.ids()}
    _append_rule(desk.root, to_rule(p))
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="yuclaw-binding-apply-"))
    try:
        inbox = tmp / "inbox"; inbox.mkdir(); b, sha = _sim_report(p["source_url"], "binding-simulation"); (inbox / f"report-{sha}.json").write_bytes(b)
        res = WA.import_reports(desk.root, inbox=inbox, receipts=tmp / "rc", roots=roots, offline=False, hold=False)      # R03-49 wr: applied from its own preview
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    out = _outcome(res); after = {i: (st.get(i)["version"], st.get(i)["spec_digest"]) for i in st.ids()}
    changed_theses = [i for i in after if after[i] != before.get(i)]
    return {"outcome": out, "matches_preview": out == preview["predicted"], "changed_theses": changed_theses, "unrelated_unchanged": all(after[i] == before[i] for i in before if i != p["target_thesis"])}


# ---------------------------------------------------------------- delivered watch reports, as inert data
TECH_HINT = re.compile(r"(?i)\b(gemini|claude code|embedding|model|provider|sdk|api)\b")


def _safe_load(path) -> tuple:
    b = pathlib.Path(path).read_bytes(); sha = hashlib.sha256(b).hexdigest()
    try:
        return b, sha, json.loads(b), None
    except ValueError as exc:
        return b, sha, None, f"unparseable JSON: {exc}"


def inspect_report(desk, path) -> dict:
    """Inspect one delivered report without importing it. Each finding is judged on its own. Nothing from the report is executed."""
    from v9.delta import source_view as SV
    p = pathlib.Path(path)
    if p.is_symlink() or p.stat().st_size > WA.MAX_REPORT_BYTES:
        return {"report": p.name, "state": "REFUSED", "reason": "symlink or larger than the bounded report size"}
    b, sha, rep, err = _safe_load(p); name_sha = p.name[7:-5] if p.name.startswith("report-") else None
    delivered = "DELIVERED_HASH_VERIFIED" if sha == name_sha else "HASH_MISMATCH"
    if rep is None:
        return {"report": p.name, "sha256": sha, "delivered": delivered, "state": "UNPARSEABLE", "reason": err, "findings": []}
    rs = WA.rules(desk.root); schema = rep.get("schema"); strict = WI._reasons_for(rep) if schema in WI.SCHEMAS else [f"schema {schema!r} not supported"]
    roots = SV.roots(desk); findings = []; inert = WA.INERT_DECLARED.get(schema, set())
    declared_fields = {"id", "sources", "recommendation", "title", "summary", "priority", "unknowns", "affected_function", "proposal", "availability", "license", "privacy_egress", "cost", "migration", "rollback", "measured_benefit", "evaluation"}
    for f in rep.get("findings", []) if isinstance(rep.get("findings"), list) else []:
        fid = f.get("id") if isinstance(f, dict) else None; r_ = {"id": fid, "title": (f or {}).get("title"), "delivered": delivered}
        if not isinstance(f, dict):
            findings.append(dict(r_, parsed=False, reason="not an object")); continue
        reasons = WI._reasons_industry({"observed_at": rep.get("observed_at"), "findings": [f]}) if schema == WI.INDUSTRY_SCHEMA else WI._reasons_for({"schema": schema, "observed_at": rep.get("observed_at"), "findings": [f]})
        unsupported = sorted(set(f) - declared_fields) if schema == WI.INDUSTRY_SCHEMA else []
        srcs = f.get("sources") if isinstance(f.get("sources"), list) else [{"url": f.get("source")}]
        prose = " ".join(str(v) for k, v in f.items() if isinstance(v, str) and k != "id"); inst = bool(WA.INSTRUCTION.search(prose))
        bad_keys = sorted({path for path, k in WA._keys(f) if k.lower() in WA.FORBIDDEN_KEYS and f"findings[].{path}" not in inert})
        rows = []
        for s_ in srcs:
            url = (s_ or {}).get("url"); rule = next((x for x in rs if x["source_url"] == url), None)
            rows.append({"url": url, "publication_date": (s_ or {}).get("publication_date"), "event_date": (s_ or {}).get("event_date"), "retrieved_at": (s_ or {}).get("retrieved_at"), "sha256": (s_ or {}).get("sha256"), "rule_id": (rule or {}).get("rule_id"), "local_snapshot": bool(url and str(url).startswith("https") and WA.locate_snapshot(url, roots))})
        bound = next((x["rule_id"] for x in rows if x["rule_id"]), None)
        tech = bool(TECH_HINT.search(f.get("title") or "")) and not bound
        r_.update(parsed=not reasons and not bad_keys and not inst, invalid_reasons=reasons, unsupported_descriptive_fields=unsupported, forbidden_keys=bad_keys, instruction_like=inst, sources=rows, recommendation=f.get("recommendation"), category="TECHNOLOGY_NOTE" if tech else ("BOUND_SOURCE" if bound else "RESEARCH_NOTE"),
                  rule_id=bound, states={"delivered": delivered == "DELIVERED_HASH_VERIFIED", "parsed": not reasons and not bad_keys and not inst, "linked_as_note": False, "simulated_as_input": False, "used_in_draft": False},
                  activates_provider=False, financial_evidence=False, note="a recommendation or vendor change here is data; nothing is enabled, retrieved or upgraded" if tech else None)
        findings.append(r_)
    groups = {}
    for fi in findings:
        for s_ in fi.get("sources") or [{"url": None}]:
            groups.setdefault(s_.get("url"), []).append(fi["id"])
    out = {"report": p.name, "sha256": sha, "delivered": delivered, "schema": schema, "strict_import": "WOULD_IMPORT" if not strict else "WOULD_REFUSE_WHOLE_REPORT", "strict_import_reasons": strict, "findings": findings, "duplicate_sources": {u: ids for u, ids in groups.items() if len(ids) > 1 and u}, "nonpriority_observations": [{k: o.get(k) for k in ("category", "status", "note")} for o in rep.get("nonpriority_observations", []) if isinstance(o, dict)], "unprocessed_report_sections": sorted(set(rep) - {"schema", "run_id", "observed_at", "findings", "nonpriority_observations"}), "adapter": None}
    return out


def valid_subset(rep: dict, inspected: dict) -> tuple[bytes, list]:
    """A data-only subset of the valid findings, for import in an isolated copy. Omitted findings are listed with their reason."""
    keep = [f for f, fi in zip(rep["findings"], inspected["findings"]) if fi.get("parsed") and not fi.get("instruction_like")]
    omit = [{"id": fi["id"], "reason": "; ".join(fi.get("invalid_reasons") or ["forbidden keys or instruction-like text"])} for fi in inspected["findings"] if not fi.get("parsed")]
    sub = {"schema": rep["schema"], "run_id": rep.get("run_id"), "observed_at": rep["observed_at"], "findings": keep}
    return json.dumps(sub, sort_keys=True).encode(), omit


def link_note(desk, *, finding_id: str, report: str, target: dict, note: str) -> dict:
    """A research NOTE linking a finding to an existing matter. It is not a source statement and activates no input."""
    return R.ResearchStore(desk.root).save("NOTE", {"finding_id": finding_id, "report": report, "target": target, "note": R.clean_text(note, 1000), "note_kind": "RESEARCH_NOTE_NOT_EVIDENCE", "activates_engine_input": False}, name=f"note {finding_id}")
