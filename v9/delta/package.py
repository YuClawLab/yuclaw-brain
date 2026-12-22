"""Portable private case package (V10 R03-6 N6): one zip that reopens and recomputes a connected investigation offline.

Format "yuclaw.case.package/1" EXTENDS the thesis bundle instead of replacing it: the package embeds an unchanged
"yuclaw.thesis.bundle/1" (thesis_bundle.zip — readable by the existing `thesis-verify`) and adds typed components:
stress selection + witness + recovery, notebook (selections, weights and the catalog subset it needs), change card (with
the old same-condition spec/case), review items (as recorded, incl. routing results), workbook proposal draft, source
references/omissions and a research-controls snapshot. Every component has its own schema id and sha256 in MANIFEST.json.

Compatibility: a reader refuses (never silently drops) an unknown package schema, an unknown component schema or an
unexpected top-level field. Verification recomputes every numeric result from the package alone — no UI, no desk, no
network and no hosted provider. Review status is reported exactly as recorded; opening a package never creates or implies
an approval, and an embedded workbook proposal is checked against the packaged case so a stale apply is refused."""
from __future__ import annotations

import hashlib
import io
import json
import re
import zipfile

from v9.delta import isolation as _ISO                 # R03-48 wp: archives are opened only by the protected reader
from v9.delta import changes as C, notebook as N, stress as S, thesis as T, thesis_export as XP, workspace as w
from v9.delta.contracts import AUTHENTICITY_UNSIGNED, DeltaRefusal
from v9.delta.store import now_ts

SCHEMA = "yuclaw.case.package/5"                          # /5 (R03-12): evidence.json — what each input cites, pinned; a /4 reader must refuse it rather than drop the requirements
SCHEMA_V4 = "yuclaw.case.package/4"                       # /4 (R03-11): drafts.json — authored questions, correction proposals, boards, priority analyses, briefs, traces, mappings
SCHEMA_V3 = "yuclaw.case.package/3"                       # /3 (R03-10): research.json — pinned draft scenarios, version comparison, recovery combinations, impact
SCHEMA_V2 = "yuclaw.case.package/2"                       # /2: review items carry matter ids and ledger bindings (an /1 reader must refuse, not ignore them)
SUPPORTED = {"yuclaw.case.package/1", SCHEMA_V2, SCHEMA_V3, SCHEMA_V4, SCHEMA}
MAX_PACKAGE_BYTES = 40_000_000
MAX_IMPORTED_SCENARIOS = 50
MAX_UNCOMPRESSED_BYTES, MAX_COMPRESSION_RATIO = 120_000_000, 400
AUTHORITY_KEYS = ("authentication", "op_id", "confirmation", "confirmation_code", "approval_id", "approved", "csrf", "authority_token")
_C1 = {"thesis_bundle.zip": XP.BUNDLE_SCHEMA, "stress.json": S.STRESS_SCHEMA + "#export", "notebook.json": "yuclaw.case.package.notebook/1",
       "change.json": "yuclaw.case.package.change/1", "review.json": "yuclaw.case.package.review/1", "proposal.json": "yuclaw.case.package.proposal/1",
       "sources.json": "yuclaw.case.package.sources/1", "controls.json": "yuclaw.case.package.controls/1"}
_C2 = dict(_C1, **{"review.json": "yuclaw.case.package.review/2"})
_C3 = dict(_C2, **{"research.json": "yuclaw.case.package.research/1"})
_C4 = dict(_C3, **{"drafts.json": "yuclaw.case.package.drafts/1"})
COMPONENTS_BY_VERSION = {"yuclaw.case.package/1": _C1, SCHEMA_V2: _C2, SCHEMA_V3: _C3, SCHEMA_V4: _C4, SCHEMA: dict(_C4, **{"evidence.json": "yuclaw.case.package.evidence/1"})}
COMPONENTS = COMPONENTS_BY_VERSION[SCHEMA]
REQUIRED = {"stress.json": {"request", "request_digest", "grid", "cells", "spec", "case"}, "notebook.json": {"notebook", "catalog_subset", "conditions", "view_digest"},
            "change.json": {"card", "old_spec", "old_case", "new_spec", "new_case"}, "review.json": {"items", "drafts", "owner_actions_recorded"},
            "proposal.json": {"proposal", "bound_case_digest"}, "sources.json": {"sources"}, "controls.json": {"controls"}, "research.json": {"scenarios", "comparison", "recovery", "impact"}, "drafts.json": {"authored", "corrections", "boards", "priorities", "briefs", "traces", "mappings"}}
REVIEW_ITEM_REQUIRED_V2 = {"item_id", "matter_id", "group", "ledger", "owner_reviewed"}
FIELDS = {"stress.json": {"schema", "exported_at", "stress_id", "request", "request_digest", "grid", "cells", "selected_cell", "witness", "recovery", "spec", "case", "probability_claim", "limits"},
          "notebook.json": {"schema", "notebook", "catalog_subset", "conditions", "view_digest"},
          "change.json": {"schema", "card", "old_spec", "old_case", "new_spec", "new_case"},
          "review.json": {"schema", "items", "drafts", "owner_actions_recorded"},
          "proposal.json": {"schema", "proposal", "bound_case_digest", "workbook_sha256", "status"},
          "evidence.json": {"schema", "requirements", "omission_rule", "rights", "note"}, "sources.json": {"schema", "sources", "omission_rule"}, "controls.json": {"schema", "controls"},
          "research.json": {"schema", "scenarios", "comparison", "recovery", "impact", "note"}, "drafts.json": {"schema", "authored", "corrections", "boards", "priorities", "briefs", "traces", "mappings", "rights", "omissions", "note"}}
MANIFEST_FIELDS = {"schema", "reader_min", "created_at", "entity", "thesis_id", "thesis_version", "components", "engines", "egress", "status", "replay"}
ENGINES = {"thesis_spec": T.SPEC_SCHEMA, "thesis_result": T.RESULT_SCHEMA, "stress": S.STRESS_SCHEMA, "notebook": N.SCHEMA, "change_card": C.CARD_SCHEMA}
# R03-32 W01: a package of a spec/2 (exact calculation contract) question declares it in its engines; a reader without it refuses the
# whole package (exact engines comparison) before anything is replayed. A spec/1 package keeps the original declaration byte for byte.
ENGINES_EXACT = dict(ENGINES, thesis_spec=T.SPEC_SCHEMA_EXACT)
ENGINES_FULL = dict(ENGINES, thesis_spec=T.SPEC_SCHEMA_FULL)                  # R03-33: a spec/3 (full exact contract) question; older readers refuse it
ENGINES_SHARES = dict(ENGINES, thesis_spec=T.SPEC_SCHEMA_SHARES)              # R03-37: spec/4 (converted share counts); older readers refuse it
ENGINES_KNOWN = (ENGINES, ENGINES_EXACT, ENGINES_FULL, ENGINES_SHARES)
ZDT = (2026, 1, 1, 0, 0, 0)


def _sha(b):
    return hashlib.sha256(b).hexdigest()


def _j(o):
    return json.dumps(o, sort_keys=True, indent=1, ensure_ascii=False, default=str).encode("utf-8")


def build(parts_in: dict, *, entity: str, thesis_id: str, thesis_version: int, spec_schema: str = T.SPEC_SCHEMA) -> bytes:
    """parts_in: component name -> python object (or bytes for thesis_bundle.zip). Missing optional components are omitted
    and listed as omitted in the manifest."""
    parts = {}
    for name, obj in parts_in.items():
        if name not in COMPONENTS:
            raise DeltaRefusal("PACKAGE", f"unknown component {name}")
        if obj is None:
            continue
        if name == "thesis_bundle.zip":
            parts[name] = obj
        else:
            body = dict(obj, schema=COMPONENTS[name])
            extra = set(body) - FIELDS[name]
            if extra:
                raise DeltaRefusal("PACKAGE", f"{name}: unexpected fields {sorted(extra)}")
            parts[name] = _j(body)
    if "thesis_bundle.zip" not in parts:
        raise DeltaRefusal("PACKAGE", "a case package needs the thesis bundle")
    man = {"schema": SCHEMA, "reader_min": SCHEMA, "created_at": now_ts(), "entity": entity, "thesis_id": thesis_id, "thesis_version": thesis_version,
           "components": {k: {"schema": COMPONENTS[k], "sha256": _sha(v)} for k, v in sorted(parts.items())} | {k: {"schema": COMPONENTS[k], "omitted": True} for k in COMPONENTS if k not in parts},
           "engines": {T.SPEC_SCHEMA_EXACT: ENGINES_EXACT, T.SPEC_SCHEMA_FULL: ENGINES_FULL, T.SPEC_SCHEMA_SHARES: ENGINES_SHARES}.get(spec_schema, ENGINES), "egress": "NONE — verification needs no network and no hosted provider", "status": "DRAFT — review status inside is as recorded; nothing here is an approval",
           "replay": "python3 -m v9.delta package-verify <this zip>"}
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for k in sorted(parts):
            z.writestr(zipfile.ZipInfo(k, date_time=ZDT), parts[k])
        z.writestr(zipfile.ZipInfo("MANIFEST.json", date_time=ZDT), _j(man))
    return buf.getvalue()


def _authority_keys(o, path=""):
    out = []
    if isinstance(o, dict):
        for k, v in o.items():
            if k in AUTHORITY_KEYS and v not in (None, False, "", [], {}):
                out.append(f"{path}.{k}" if path else k)
            out += _authority_keys(v, f"{path}.{k}" if path else k)
    elif isinstance(o, list):
        for i, v in enumerate(o):
            out += _authority_keys(v, f"{path}[{i}]")
    return out


def open_package(data: bytes) -> tuple[dict, dict]:
    if len(data) > MAX_PACKAGE_BYTES:
        raise DeltaRefusal("PACKAGE_TOO_LARGE", f"{len(data)} bytes > {MAX_PACKAGE_BYTES}")
    try:
        z = _ISO.open_zip(data)
        names = z.namelist()
        if len(set(names)) != len(names):
            raise DeltaRefusal("PACKAGE_INTEGRITY", "duplicate names in the archive")
        if any(n.startswith("/") or ".." in n.split("/") or "\\" in n or "/" in n for n in names):
            raise DeltaRefusal("PACKAGE_INTEGRITY", f"a path outside the archive root: {[n for n in names if '/' in n or '..' in n][:3]}")
        infos = z.infolist()
        if sum(i.file_size for i in infos) > MAX_UNCOMPRESSED_BYTES or any(i.compress_size and i.file_size / i.compress_size > MAX_COMPRESSION_RATIO for i in infos):
            raise DeltaRefusal("PACKAGE_TOO_LARGE", "uncompressed size or compression ratio above the limit; nothing was read")
        man = json.loads(z.read("MANIFEST.json"))
    except (KeyError, zipfile.BadZipFile, json.JSONDecodeError) as exc:
        raise DeltaRefusal("PACKAGE_UNREADABLE", str(exc)) from None
    if man.get("schema") not in SUPPORTED or man.get("reader_min") not in SUPPORTED or man.get("reader_min") != man.get("schema"):
        raise DeltaRefusal("UNSUPPORTED_PACKAGE_VERSION", f"package schema {man.get('schema')!r} (the package declares it needs a reader of {man.get('reader_min')!r}); this reader supports {sorted(SUPPORTED)} — nothing was read")
    if set(man) - MANIFEST_FIELDS:
        raise DeltaRefusal("UNSUPPORTED_PACKAGE_FIELD", f"manifest fields {sorted(set(man) - MANIFEST_FIELDS)} are not understood by this reader; refusing rather than dropping them")
    if man.get("engines") not in ENGINES_KNOWN:
        raise DeltaRefusal("UNSUPPORTED_ENGINE_VERSION", f"package engines {man.get('engines')} differ from this reader's {list(ENGINES_KNOWN)}")
    parts = {}; comps = COMPONENTS_BY_VERSION[man["schema"]]
    if not isinstance(man.get("components"), dict):
        raise DeltaRefusal("PACKAGE_INCOMPLETE", "the manifest lists no components; nothing was replayed")
    for k, meta in man["components"].items():
        if k not in comps or meta.get("schema") != comps[k]:
            raise DeltaRefusal("UNSUPPORTED_COMPONENT", f"{k}: schema {meta.get('schema')!r} is not supported")
        if meta.get("omitted"):
            continue
        try:
            b = z.read(k)
        except KeyError:
            raise DeltaRefusal("PACKAGE_INCOMPLETE", f"{k}: listed in the manifest but missing from the archive — nothing was replayed") from None
        if _sha(b) != meta["sha256"]:
            raise DeltaRefusal("PACKAGE_INTEGRITY", f"{k}: sha256 mismatch")
        if k == "thesis_bundle.zip":
            parts[k] = b; continue
        obj = json.loads(b)
        if set(obj) - FIELDS[k]:
            raise DeltaRefusal("UNSUPPORTED_COMPONENT_FIELD", f"{k}: fields {sorted(set(obj) - FIELDS[k])} are not understood; refusing rather than dropping them")
        if REQUIRED.get(k, set()) - set(obj):
            raise DeltaRefusal("MISSING_REQUIRED_FIELD", f"{k}: required fields {sorted(REQUIRED[k] - set(obj))} are missing")
        if k == "review.json":
            if man["schema"] in (SCHEMA_V2, SCHEMA_V3, SCHEMA_V4, SCHEMA) and any(REVIEW_ITEM_REQUIRED_V2 - set(i) for i in obj["items"]):
                raise DeltaRefusal("MISSING_REQUIRED_FIELD", "review.json: an item lacks matter_id / ledger bindings required by package /2")
            if any(i.get("owner_reviewed") for i in obj["items"]) or any(d.get("is_owner_decision") for d in obj["drafts"]) or obj.get("owner_actions_recorded"):
                raise DeltaRefusal("PACKAGE_AUTHORITY_REFUSED", "a package cannot carry or install owner decisions; they exist only in the owning workspace's records")
        if k == "drafts.json":
            bad = _authority_keys(obj)
            if bad:
                raise DeltaRefusal("PACKAGE_AUTHORITY_REFUSED", f"drafts.json carries authority-like fields {bad[:5]}: a package conveys no confirmation, approval or owner decision")
        if k == "research.json":
            bad = _authority_keys(obj)
            if bad or any(sc.get("is_owner_decision") for sc in obj["scenarios"]):
                raise DeltaRefusal("PACKAGE_AUTHORITY_REFUSED", f"research.json carries authority-like fields {bad[:5]}: a package conveys no confirmation, approval or owner decision")
        parts[k] = obj
    extra = set(z.namelist()) - set(man["components"]) - {"MANIFEST.json"}
    if extra:
        raise DeltaRefusal("PACKAGE_INTEGRITY", f"unlisted files {sorted(extra)}")
    unaccounted = sorted(set(comps) - set(man["components"]))           # R03-43 xe (CH13): every writer lists EVERY component of its schema, carried or
    if unaccounted:                                                       # {"omitted": true}; a component that is neither is not an intended omission
        raise DeltaRefusal("PACKAGE_INCOMPLETE", f"the manifest does not account for {unaccounted}: neither carried nor declared omitted (a {man['schema']} writer lists every component); nothing was replayed")
    if (man["components"].get("thesis_bundle.zip") or {}).get("omitted"):
        raise DeltaRefusal("PACKAGE_INCOMPLETE", "thesis_bundle.zip is required and cannot be omitted; nothing was replayed")
    return man, parts


def verify(data: bytes, *, hosted_request: dict | None = None, apply_attempt: bool = True) -> dict:
    man, parts = open_package(data); out = {"package": SCHEMA, "thesis_id": man["thesis_id"], "components": {}, "network": "NOT_USED", "hosted_inference": "DISABLED", "authenticity": AUTHENTICITY_UNSIGNED}
    om = sorted(k for k, v in man["components"].items() if v.get("omitted"))           # R03-43 xe (CH13): what the sender declared omitted, as declared
    out["omitted"] = om
    out["completeness"] = {"state": "SENDER_DECLARED_OMISSIONS" if om else "ALL_COMPONENTS_CARRIED", "omitted": om,
                           "rule": "an omission is declared by the sender in an unsigned manifest: this package cannot show whether it was intended; compare with an inventory or digest you obtained separately from the sender"}
    vb = XP.verify_bundle(parts["thesis_bundle.zip"]); out["components"]["thesis"] = {k: vb[k] for k in ("integrity", "arithmetic", "chronology", "semantic")}
    z = _ISO.open_zip(parts["thesis_bundle.zip"]); spec = T.loads(z.read("spec.json").decode()); case = json.loads(z.read("case.json"))
    if spec.get("schema") != man["engines"].get("thesis_spec"):                 # R03-32 W01: the declared calculation contract is the one carried
        raise DeltaRefusal("UNSUPPORTED_ENGINE_VERSION", f"the package declares {man['engines'].get('thesis_spec')!r} but carries a {spec.get('schema')!r} question; nothing was replayed")
    if "inverse_witness" in spec:                                               # R03-37 W02: the saved inverse search is rerun from the carried question alone
        from v9.delta import qinverse as QI
        out["components"]["inverse_search"] = QI.replay(spec, case)
    if "stress.json" in parts:
        sx = parts["stress.json"]
        same = sx["spec"]["spec_digest"] == spec["spec_digest"] and w.digest(sx["case"]) == w.digest(case)
        rp = S.replay_export(sx)
        out["components"]["stress"] = {"bound_to_thesis": same, "replay": rp["status"], "checks": rp["checks"], "selected_cell": sx["selected_cell"],
                                       "first_failure": ((sx.get("witness") or {}).get("summary") or {}).get("first_failure"), "terminal": ((sx.get("witness") or {}).get("summary") or {}).get("terminal")}
    if "notebook.json" in parts:
        nb = parts["notebook.json"]; v = N.build(nb["notebook"], nb["catalog_subset"], nb["conditions"])
        out["components"]["notebook"] = {"view_digest_match": v["view_digest"] == nb["view_digest"], "combined": v["combined"]["status"], "notebook_id": nb["notebook"].get("notebook_id"),
                                         "weights_as_entered": [f.get("weight") for f in nb["notebook"]["funds"]]}
    if "change.json" in parts:
        ch = parts["change.json"]; cd = ch["card"]
        so, co, sn, cn = ch["old_spec"], ch["old_case"], ch["new_spec"], ch["new_case"]
        smo = S.summary(so, co, T.evaluate(so, co, T.engine_assumptions(so))); smn = S.summary(sn, cn, T.evaluate(sn, cn, T.engine_assumptions(sn)))
        out["components"]["change"] = {"kind": cd["kind"], "old_answer_reproduced": C.result_digest(smo) == cd["old"]["result_digest"], "new_answer_reproduced": C.result_digest(smn) == cd["new"]["result_digest"],
                                       "new_is_this_thesis": sn["spec_digest"] == spec["spec_digest"]}
    if "review.json" in parts:
        rv = parts["review.json"]
        out["components"]["review"] = {"items": len(rv["items"]), "owner_reviewed_true": sum(1 for i in rv["items"] if i.get("owner_reviewed")), "drafts": len(rv["drafts"]),
                                       "owner_actions_recorded": rv["owner_actions_recorded"], "status": "AS_RECORDED_IN_PACKAGE — not an approval in the opening workspace"}
    if "proposal.json" in parts and apply_attempt:
        pp = parts["proposal.json"]; p = pp["proposal"]
        cur = w.digest(case); stale = p["source_versions"]["case_digest"] != cur
        out["components"]["proposal"] = {"digest_ok": p["proposal_digest"] == _proposal_digest(p), "bound_case_is_packaged_case": not stale,
                                         "apply": "REFUSED_STALE_SOURCES" if stale else "REFUSED_NOT_APPROVED (no approval travels in a package)",
                                         "period_identity": _period_identity_replay(p, spec, case)}
    if "research.json" in parts:
        out["components"]["research"] = _verify_research(parts, spec, case)
    if "drafts.json" in parts:
        from v9.delta import package_drafts as PD
        out["components"]["drafts"] = PD.verify(parts["drafts.json"], bound=(man["thesis_id"], man.get("thesis_version"), spec, case))
    if hosted_request is not None:
        from v9.delta import routing as RT
        r = RT.Router().route(hosted_request)                              # no provider is registered in a package replay
        out["hosted_call"] = {"model_step": r.get("model_step"), "decision": r["decision"], "status": "REFUSED — hosted inference disabled; deterministic result kept"}
    nums = [out["components"]["thesis"]["integrity"] == "PASS", out["components"]["thesis"]["arithmetic"] == "PASS"] + \
           [out["components"].get("stress", {}).get("replay", "REPRODUCED") == "REPRODUCED", out["components"].get("notebook", {}).get("view_digest_match", True),
            out["components"].get("change", {}).get("new_answer_reproduced", True), out["components"].get("change", {}).get("old_answer_reproduced", True),
            not str(out["components"].get("proposal", {}).get("period_identity", "")).startswith("MISMATCH"), out["components"].get("research", {}).get("status", "REPRODUCED") == "REPRODUCED", out["components"].get("drafts", {}).get("status", "REPRODUCED") == "REPRODUCED"]
    out["result"] = "REPRODUCED" if all(nums) and (out["components"].get("inverse_search") or {"state": "REPRODUCED"})["state"] == "REPRODUCED" else "NOT_REPRODUCED"
    return out


def _verify_research(parts, spec, case) -> dict:
    """Recompute every research record from the package alone: each scenario on the packaged thesis version, the version
    comparison from the packaged old/new specs and cases, the recovery combinations from the packaged witness and levers."""
    from v9.delta import bridge as BR, review_ws as RW
    r = parts["research.json"]; res = {"scenarios": [], "comparison": None, "recovery": None}
    for sc in r["scenarios"]:
        if sc["thesis"]["spec_digest"] != spec["spec_digest"]:
            res["scenarios"].append({"scenario_id": sc["scenario_id"], "revision": sc["revision"], "status": "NOT_THIS_VERSION"}); continue
        comp = RW.scenario_computation(spec, case, {u: [i] for u, i in sc["selection"].items()})
        res["scenarios"].append({"scenario_id": sc["scenario_id"], "revision": sc["revision"], "name": sc["name"],
                                 "status": "REPRODUCED" if comp["computation_digest"] == sc["computation_digest"] and comp["witness"] == sc["witness"] else "NOT_REPRODUCED",
                                 "first_unmet_payment": (comp["result"].get("first_unmet_payment") or {}).get("date")})
    if r.get("comparison") and "change.json" in parts:
        ch = parts["change.json"]; c = r["comparison"]
        again_ref = BR.compare_versions({k: c["a"][k] for k in ("thesis_id", "version")}, ch["old_spec"], ch["old_case"], {k: c["b"][k] for k in ("thesis_id", "version")}, ch["new_spec"], ch["new_case"])
        res["comparison"] = {"status": "REPRODUCED" if again_ref["comparison_digest"] == c["comparison_digest"] else "NOT_REPRODUCED", "kind": c["classification"]["kind"],
                             "bridge_total": (c.get("bridge") or {}).get("total"), "order": (c.get("bridge") or {}).get("order")}
    if r.get("recovery") and "stress.json" in parts:
        sx = parts["stress.json"]; wit = sx.get("witness") or {}
        if wit.get("assumptions") is not None:
            again = S.recovery_sets(spec, case, wit["assumptions"], sx["request"].get("levers") or [])
            same = [(x["levers"], x["status"], x.get("result_digest")) for x in again["results"]] == [(x["levers"], x["status"], x.get("result_digest")) for x in r["recovery"]["results"]]
            res["recovery"] = {"status": "REPRODUCED" if same else "NOT_REPRODUCED", "minimal_successful_sets": [m["levers"] for m in again["minimal_successful_sets"]]}
            ne = again.get("not_evaluated") or []                         # R0338-IR-09: the recipient is told what the page says (R0338-COMBO-01), from its own recomputation
            res["recovery"].update(complete=not ne, not_evaluated=[{k: lv.get(k) for k in ("id", "kind", "label", "status", "reason")} for lv in ne])
            if ne:
                from v9.delta import stress_view as SV                     # the same words as the stress page
                res["recovery"]["statement"] = dict(SV.CX_T["incomplete"])
    flags = [x["status"] == "REPRODUCED" for x in res["scenarios"] if x["status"] != "NOT_THIS_VERSION"] + [res[k]["status"] == "REPRODUCED" for k in ("comparison", "recovery") if res[k]]
    res["status"] = "REPRODUCED" if all(flags) else "NOT_REPRODUCED"
    res["authority"] = "NONE — research records are drafts; no confirmation, approval or owner decision travels in a package"
    return res


def _drafts_any(d) -> bool:
    return bool(d and (d["authored"] or d["records"] or d["refused"]))


_THESIS_ABSENT = re.compile(r"THESIS: (no thesis \S+|\S+: no version \S+)$")     # R03-40 wc: ThesisStore.get's two not-found refusals


def import_research(data: bytes, desk_root) -> dict:
    """Recreate a package's DRAFT scenarios in this workspace: only when the package reproduces and the pinned thesis version
    exists here with the same spec digest. Idempotent (same record → same scenario); nothing else is imported. R03-40 wc (FX-05): every
    check that can refuse runs before the first write (drafts or scenarios), so a refusal imports nothing."""
    import pathlib as _pl
    from v9.delta import review_ws as RW
    v = verify(data, apply_attempt=False)
    if v["result"] != "REPRODUCED":
        raise DeltaRefusal("PACKAGE_NOT_REPRODUCED", "the package does not reproduce; nothing imported")
    man, parts = open_package(data)
    scs = (parts.get("research.json") or {}).get("scenarios") or []
    if len(scs) > MAX_IMPORTED_SCENARIOS:
        raise DeltaRefusal("PACKAGE_TOO_LARGE", f"{len(scs)} scenarios > {MAX_IMPORTED_SCENARIOS}")
    root = _pl.Path(desk_root); st = T.ThesisStore(root / "theses"); store = RW.ScenarioStore(root / "review"); out = {"imported": 0, "already_present": 0, "refused": []}
    pinned = {}
    for sc in scs:                                                        # R03-40 wc (FX-05): every pinned thesis version, and the draft-scenario
        key = (sc["thesis"]["id"], sc["thesis"]["version"])                # journal, are read BEFORE anything (drafts or scenarios) is written, so a
        if key in pinned:                                                 # typed refusal leaves the workspace as it was (all or nothing)
            continue
        try:
            pinned[key] = st.get(*key)
        except DeltaRefusal as exc:                                       # R03-40 wc (review Q3): only "not in this workspace" means not present;
            if exc.code != "THESIS" or not _THESIS_ABSENT.match(str(exc)):   # a missing/incomplete/damaged journal or an unsupported or altered
                raise                                                     # version is a typed refusal of its own (nothing imported)
            pinned[key] = None
    known = {r_["record_digest"] for r_ in store.records()} if scs else set()
    drafts_out = None
    if "drafts.json" in parts:
        from v9.delta import package_drafts as PD
        drafts_out = PD.import_drafts(parts["drafts.json"], desk_root)
    if "research.json" not in parts:
        return {"imported": 0, "already_present": 0, "refused": [], "note": "no research records in this package"} | ({"drafts": drafts_out} if _drafts_any(drafts_out) else {})
    for sc in scs:
        have = pinned[(sc["thesis"]["id"], sc["thesis"]["version"])]
        if have is None or have["spec"]["spec_digest"] != sc["thesis"]["spec_digest"]:
            out["refused"].append({"scenario": sc["scenario_id"], "reason": "the pinned thesis version is not present in this workspace; nothing substituted"}); continue
        if sc["record_digest"] in known:
            out["already_present"] += 1; continue
        rec = {k: v for k, v in sc.items() if k in set(sc) - {"scenario_id"}}
        rec["revision"] = 1; rec["parent_revision"] = None; rec["scenario_id"] = "SC-NEW"
        store._write(rec); out["imported"] += 1; known.add(sc["record_digest"])
    if _drafts_any(drafts_out):
        out["drafts"] = drafts_out
    return out


def _period_identity_replay(p, spec, case) -> str:
    """Re-derive the proposal's column intervals from the packaged case (R03-8 P1); a proposal drafted before R03-8 states none."""
    from v9.delta import xlupdate as X
    pi = p.get("period_identity")
    if pi is None:
        return "NOT_RECORDED (proposal drafted before period identities were bound)"
    if p["source_versions"]["case_digest"] != w.digest(case):
        return "NOT_CHECKED (the proposal binds another case than the packaged one)"
    cur = X.period_identity(spec, case, [r_["key"] for r_ in pi["periods"]]); d = cur["problems"] + X.identity_differences(pi, X._identity_core(cur))
    return "MISMATCH: " + "; ".join(d) if d else "MATCH"


def _proposal_digest(p):
    from v9.delta import xlupdate as X
    return X.digest({k: v for k, v in p.items() if k not in ("proposal_digest", "status", "created_at", "note")})


def from_desk(desk, thesis_id: str, *, version: int | None = None, cell: str | None = None, notebook_id: str | None = None) -> bytes:
    """Assemble the package for one thesis version from the desk's own records (nothing recomputed is altered)."""
    from v9.delta import canada_view as CV, controls as CT, review_view as RV, stress_view as SV, thesis_view as TV, notebook_view as NV
    st = TV.store_for(desk); rec = st.get(thesis_id, version); spec = rec["spec"]; case = st.case(spec["case"]["digest"])
    res = T.run_thesis(spec, case); parts = {"thesis_bundle.zip": XP.build_bundle(spec, case, res)}
    req, srec = SV.current(desk, thesis_id, spec, case, {})
    if req:
        g = S.grid(spec, case, req); parts["stress.json"] = dict(S.export(spec, case, req, g, cell, srec), exported_at=None)   # no wall-clock inside components (manifest has created_at)
    cat = CV.catalog(desk); nst = NV.store_for(desk)
    nid = notebook_id or next((i for i in nst.ids() if thesis_id in (nst.get(i).get("bindings") or {})), None)
    if nid:
        nb = nst.get(nid); conds = N.conditions_from_desk(desk.root, cat)
        sub = {"etfs": {f["ticker"]: cat["etfs"][f["ticker"]] for f in nb["funds"]}, "issuer_keys": cat.get("issuer_keys", {}), "companies": cat.get("companies", {})}
        parts["notebook.json"] = {"notebook": nb, "catalog_subset": sub, "conditions": conds, "view_digest": N.build(nb, sub, conds)["view_digest"]}
    cards = [r_ for r_ in C.ChangeStore(desk.root / "changes").records() if r_["card"]["thesis_id"] == thesis_id and r_["card"]["new"]["spec_digest"] == spec["spec_digest"]]
    if cards:
        cd = cards[-1]["card"]; old = st.get(thesis_id, cd["old"]["version"]); oc = st.case(old["spec"]["case"]["digest"])
        ps = C._same_condition(old["spec"], spec, oc)
        parts["change.json"] = {"card": cd, "old_spec": ps, "old_case": oc, "new_spec": spec, "new_case": case}
    try:
        ws = RV.build(desk); items = [i for i in ws["items"] if i.get("thesis_id") == thesis_id]
        parts["review.json"] = {"items": items, "drafts": [d for i in items for d in i.get("drafts", [])], "owner_actions_recorded": ws["owner_actions_synthesized"]}
    except DeltaRefusal:
        pass
    wb = desk.root / "workbooks" / "inbox"
    for f in sorted(wb.glob(f"{spec['entity']}_*.xlsx")) if wb.exists() else []:
        try:
            from v9.delta import workbook_view as WV
            data, wbv, p, *_ = WV.build(desk, spec["entity"], thesis_id, f.name)
            parts["proposal.json"] = {"proposal": p, "bound_case_digest": p["source_versions"]["case_digest"], "workbook_sha256": wbv["sha256"], "status": "DRAFT_NOT_APPROVED"}
            break
        except DeltaRefusal:
            continue
    parts["sources.json"] = {"sources": [{k: s_.get(k) for k in ("title", "url", "available_at", "retrieved_at", "accession")} | {"included": False, "reason": "reference only: short quoted passages travel inside the case; full documents are not redistributed"}
                                         for s_ in case.get("sources", [])], "omission_rule": "documents are referenced by URL and date; passages quoted in the case are kept verbatim"}
    parts["controls.json"] = {"controls": CT.status(desk)}
    from v9.delta import bridge as BR, review_ws as RW
    scs = [r_ for r_ in RW.ScenarioStore(desk.root / "review").records() if r_["thesis"]["id"] == thesis_id and r_["thesis"]["spec_digest"] == spec["spec_digest"]][-MAX_IMPORTED_SCENARIOS:]
    comp = None
    if "change.json" in parts:
        ch = parts["change.json"]
        comp = BR.compare_versions({"thesis_id": thesis_id, "version": ch["card"]["old"]["version"]}, ch["old_spec"], ch["old_case"], {"thesis_id": thesis_id, "version": rec["version"]}, ch["new_spec"], ch["new_case"])
    recov = None
    if "stress.json" in parts and (parts["stress.json"].get("witness") or {}).get("assumptions") is not None:
        sx = parts["stress.json"]; recov = S.recovery_sets(spec, case, sx["witness"]["assumptions"], sx["request"].get("levers") or [])
    imp = None
    if cards:
        try:
            imp = C.impact(desk, cards[-1]["card"])
        except DeltaRefusal:
            imp = None
    from v9.delta import package_drafts as PD
    drafts = PD.collect(desk, thesis_id, spec, case, rec)
    if drafts:
        parts["drafts.json"] = drafts
    try:
        from v9.delta import evidence as EV, package_sources as PS
        parts["evidence.json"] = PS.requirements_from_desk(desk, thesis_id, rec["version"], EV.completeness(desk, thesis_id, rec["version"]))
    except DeltaRefusal:
        pass
    parts["research.json"] = {"scenarios": scs, "comparison": comp, "recovery": recov, "impact": imp,
                              "note": "draft research data: scenarios, comparison method/order, recovery combinations and impact context; no confirmation, approval or owner decision"}
    return build(parts, entity=spec["entity"], thesis_id=thesis_id, thesis_version=rec["version"], spec_schema=spec.get("schema") or T.SPEC_SCHEMA)


def compatibility_check(data: bytes) -> dict:
    """R03-11 reserve R5: what this reader can and cannot do with a package, before anything is imported. Reports arithmetic replay
    and source verification separately; a ZIP that opens is not by itself portable."""
    out = {"schema": "yuclaw.package-compatibility/1", "reader_supports": sorted(SUPPORTED), "this_package": None, "arithmetic_replay": "NOT_RUN", "semantic_source_verification": "NOT_POSSIBLE_FROM_PACKAGE — archived documents are not included", "platform": {"requires": "CPython 3.10+; LibreOffice only for workbook recalculation", "tested": "Linux aarch64"}, "problems": []}
    try:
        z = _ISO.open_zip(data); man = json.loads(z.read("MANIFEST.json")); out["this_package"] = {k: man.get(k) for k in ("schema", "reader_min", "thesis_id", "thesis_version", "entity")}
    except (KeyError, zipfile.BadZipFile, json.JSONDecodeError) as exc:
        out["problems"].append(f"PACKAGE_UNREADABLE: {exc}"); out["verdict"] = "CANNOT_READ"; return out
    if man.get("schema") not in SUPPORTED or man.get("reader_min") not in SUPPORTED:
        out["problems"].append(f"UNSUPPORTED_PACKAGE_VERSION: needs {man.get('reader_min')!r}"); out["verdict"] = "CANNOT_READ"; return out
    try:
        man2, parts = open_package(data)
    except DeltaRefusal as exc:
        out["problems"].append(f"{exc.code}: {exc}"); out["verdict"] = "REFUSED"; return out
    comps = man2["components"]; out["components"] = {k: ("omitted" if v.get("omitted") else "present") for k, v in comps.items()}; out["engine_schemas"] = man2.get("engines"); out["engines_match_this_reader"] = man2.get("engines") in ENGINES_KNOWN
    src = (parts.get("sources.json") or {}).get("sources", []); out["source_documents"] = {"referenced": len(src), "included": sum(1 for s_ in src if s_.get("included")), "reason": (parts.get("sources.json") or {}).get("omission_rule")}
    out["workbook_template_support"] = "yuclaw.thesis-inputs/1 only"; out["authority"] = "NONE — an import creates drafts only"
    v = verify(data); out["arithmetic_replay"] = v["result"]; out["component_replay"] = {k: (c.get("status") or c.get("replay") or c.get("arithmetic")) for k, c in v["components"].items()}
    out["verdict"] = "READABLE_ARITHMETIC_REPRODUCED" if v["result"] == "REPRODUCED" else "READABLE_ARITHMETIC_NOT_REPRODUCED"
    return out
