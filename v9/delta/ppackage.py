"""Reference-only project packages (V10 R03-13 W11/W13). A project spans several questions and calendars, which the per-question case package cannot hold, so this wraps its record types in one bounded zip with its own schema and the same evidence-requirement format.
Source documents are never included: the recipient supplies matching bytes. Arithmetic replay and source verification are separate claims. A package with an unknown schema, a missing component or changed bytes never reports as reproduced."""
from __future__ import annotations

import datetime
import hashlib
import io
import json
import pathlib
import re
import zipfile

from v9.delta import isolation as _ISO                 # R03-48 wp: archives are opened only by the protected reader
from v9.delta import bridges as B, frontier as F, package_sources as PS, paycal as PC, research as R, workplan as WP
from v9.delta.contracts import DeltaRefusal

SCHEMA = "yuclaw.project.package/1"
COMPONENTS = {"project.json": "yuclaw.project.package.project/1", "records.json": "yuclaw.project.package.records/1", "replay.json": "yuclaw.project.package.replay/1", "evidence.json": PS.SCHEMA}
MAX_BYTES, MAX_UNCOMPRESSED = 20_000_000, 200_000_000
MANIFEST_FIELDS = {"schema", "project", "checkpoint", "components", "reference_only", "note"}
ZDT = (2026, 1, 1, 0, 0, 0)


def _j(o) -> bytes:
    return (json.dumps(o, sort_keys=True, ensure_ascii=False, separators=(",", ":"), default=str) + "\n").encode("utf-8")


def _sha(b):
    return hashlib.sha256(b).hexdigest()


def _cal(b):
    return {k: v for k, v in b.items() if k not in ("project", "derived_from")}


def _sanitize_paths(o, path="$") -> list:
    """Absolute local paths never leave the desk."""
    out = []
    if isinstance(o, dict):
        for k, v in o.items():
            out += _sanitize_paths(v, f"{path}.{k}")
    elif isinstance(o, list):
        for i, v in enumerate(o):
            out += _sanitize_paths(v, f"{path}[{i}]")
    elif isinstance(o, str) and o.startswith(("/home/", "/Users/", "/tmp/", "C:\\")):
        out.append(path)
    return out


def _replay_for(records: list) -> dict:
    out = {"calendars": {}, "bridges": {}, "frontiers": {}, "workplans": {}}
    for r in records:
        k = r["kind"]; b = r["body"]; key = f'{r["id"]}@{r["revision"]}'
        if k == "SCHEDULE":
            run = PC.run(_cal(b)); out["calendars"][key] = {"calendar_digest": run["calendar_digest"], "result_digest": run["result"]["result_digest"], "status": run["status"], "worst": run["worst"]}
        elif k == "BRIDGE":
            again = B.compute(b["op"], b["inputs"][0]["observation"], b["inputs"][1]["observation"], recon={"action": "EXPLAIN_CONVENTION", "spec": {"kind": "RESTATEMENT"}} if b.get("recon") else None)
            out["bridges"][key] = {"result_digest": (again.get("result") or {}).get("digest"), "state": again["state"]}
        elif k == "FRONTIER":
            cal = next((x["body"] for x in records if x["kind"] == "SCHEDULE" and x["id"] == b["calendar"]["id"] and x["revision"] == b["calendar"]["rev"]), None)
            if cal is None:
                out["frontiers"][key] = {"state": "CALENDAR_MISSING"}
            else:
                res = F.explore(_cal(cal), b["request"]); out["frontiers"][key] = {"result_digest": res["result_digest"], "holds": res["holds"], "evaluated": res["evaluated"]}
        elif k == "WORKPLAN" and b.get("evaluation") and b.get("calendar"):
            cal = next((x["body"] for x in records if x["kind"] == "SCHEDULE" and x["id"] == b["calendar"]["id"] and x["revision"] == b["calendar"]["rev"]), None)
            if cal is None:
                out["workplans"][key] = {"state": "CALENDAR_MISSING"}
            else:
                ev = WP.evaluate(_cal(cal), b["tasks"], op=b["evaluation"]["condition"]["op"], threshold=b["evaluation"]["condition"]["threshold"], max_evals=b["evaluation"]["cap"]); out["workplans"][key] = {"analysis_digest": ev["analysis_digest"]}
    return out


def _requirements(records: list, shelf_rows: list) -> list:
    reqs = []; seen = set()
    def add(oid_, ob, url=None, quote=None):
        if oid_ in seen or not ob:
            return
        seen.add(oid_); sha = (ob.get("source") or {}).get("doc_sha256")
        reqs.append({"id": oid_, "input": ob.get("metric"), "name": None, "url": url, "sha256": sha, "fact_id": None, "quote": quote, "quote_sha256": None, "text_view_sha256": None, "byte_start": None, "byte_end": None, "occurrence": None, "observation": ob, "pin_state": "PINNED" if sha else "UNPINNED", "rights": "REFERENCE_ONLY", "included": False})
    for r in shelf_rows:
        if r.get("state") == "OK":
            add(r["oid"], r["observation"], r.get("url"))
    for r in records:
        if r["kind"] in ("RECONCILIATION", "BRIDGE"):
            for i in r["body"]["inputs"]:
                add(i["oid"], i.get("observation"), i.get("url"))
    return reqs


def _collect(desk, members: list, ck: dict | None, exclude=frozenset()) -> list:
    """R03-40 wc: a member record that cannot be read is no longer skipped without a word (the recipient then found it missing): export()
    refuses it by name first (blockers, state ABSENT). Only a record the sender explicitly excluded (`exclude`, (id, revision) pairs) is left out."""
    st = R.ResearchStore(desk.root); out = []; seen = set()
    def take(k, id_, rev):
        key = (k, id_, rev)
        if key in seen or (id_, rev) in exclude:
            return
        try:
            r = st.get(id_, rev)
        except DeltaRefusal:
            if exclude:                                                     # an excluded record's dependency: reported by blockers(), never silently
                return
            raise
        seen.add(key); out.append({"kind": r["kind"], "id": r["id"], "revision": r["revision"], "name": r["name"], "body": r["body"]})
        return r
    for m in members:
        if m["kind"] in ("SCHEDULE", "BRIDGE", "RECON", "FRONTIER", "WORKPLAN"):
            r = take(m["kind"], m["id"], m.get("rev") or _latest_rev(st, m["id"]))
            if r and m["kind"] == "FRONTIER":
                take("SCHEDULE", r["body"]["calendar"]["id"], r["body"]["calendar"]["rev"])
            if r and m["kind"] == "WORKPLAN" and r["body"].get("calendar"):
                take("SCHEDULE", r["body"]["calendar"]["id"], r["body"]["calendar"]["rev"])
    return out


def _latest_rev(st, rid):
    try:
        return st.get(rid)["revision"]
    except DeltaRefusal:
        return None


# ---------------------------------------------------------------- R03-40 wc (order item 5): blocked records, explicit exclusions
# A project whose required record cannot be packaged (a calendar the exact contract refuses, e.g. CALC_PRECISION; a record saved in a later
# version; a member record that is not there) is refused BY NAME (PACKAGE_BLOCKED) with what to do; nothing is exported. A PARTIAL package exists
# only when the sender selects each blocking record explicitly: the manifest then lists every exclusion with its reason, says completeness
# PARTIAL and declares EXCLUSIONS_SEMANTICS, so a reader that does not implement it (every build before R03-40) refuses the package before any
# replay instead of showing it as complete. Nothing is rounded; the excluded record's amounts are not in the package.
EXCLUSIONS_SEMANTICS = "yuclaw.project-package-exclusions/1"
EXCLUSION_FIELDS = ("kind", "id", "revision", "name", "state", "code", "reason", "selected_by")
EXCLUSION_STATES = ("REFUSED", "UNSUPPORTED_VERSION", "ABSENT", "DEPENDS_ON_BLOCKED")
SELECTED_BY = "SENDER_EXPLICIT_SELECTION"
_MEMBER_KINDS = {"SCHEDULE": "SCHEDULE", "BRIDGE": "BRIDGE", "RECON": "RECONCILIATION", "FRONTIER": "FRONTIER", "WORKPLAN": "WORKPLAN"}


def blockers(desk, rec: dict, ck: dict | None = None) -> list:
    """Every project member (and the calendar a frontier or work plan uses) that a package cannot carry as it is: [{kind, id, revision, name,
    state, code, reason}]. state: REFUSED (its replay refuses, e.g. CALC_PRECISION), UNSUPPORTED_VERSION (saved by a later build), ABSENT (the
    record or revision is not in this workspace), DEPENDS_ON_BLOCKED (it uses a blocked calendar). Reads only; nothing is written."""
    from v9.delta.contracts import UNSUPPORTED_VERSION
    st = R.ResearchStore(desk.root); out = {}; order = []

    def note(kind, id_, rev, name, state, code, reason):
        if (id_, rev) not in out:
            out[(id_, rev)] = {"kind": kind, "id": id_, "revision": rev, "name": name or "", "state": state, "code": code, "reason": reason}; order.append((id_, rev))

    def read(kind, id_, rev):
        try:
            r = st.get(id_, rev)
        except DeltaRefusal as exc:
            note(kind, id_, rev, "", "ABSENT", exc.code, str(exc)); return None
        return {"kind": r["kind"], "id": r["id"], "revision": r["revision"], "name": r["name"], "body": r["body"]}

    def replay(recs, r):
        try:
            _replay_for(recs)
        except DeltaRefusal as exc:
            note(r["kind"], r["id"], r["revision"], r["name"], "UNSUPPORTED_VERSION" if exc.code == UNSUPPORTED_VERSION else "REFUSED", exc.code, str(exc))
    for m in (ck or rec)["body"]["members"]:
        kind = _MEMBER_KINDS.get(m["kind"])
        if not kind:
            continue
        r = read(kind, m["id"], m.get("rev") or _latest_rev(st, m["id"]))
        if r is None:
            continue
        if kind in ("FRONTIER", "WORKPLAN") and (r["body"].get("calendar") and (kind == "FRONTIER" or r["body"].get("evaluation"))):
            c = r["body"]["calendar"]; cal = read("SCHEDULE", c["id"], c["rev"])
            if cal is not None:
                replay([cal], cal)
            if (c["id"], c["rev"]) in out:
                b = out[(c["id"], c["rev"])]
                note(kind, r["id"], r["revision"], r["name"], "DEPENDS_ON_BLOCKED", b["code"], f'{b["code"]}: it uses {c["id"]}@{c["rev"]}, which cannot be packaged ({b["state"]} {b["code"]})'); continue
            replay([r, cal], r)
        else:
            replay([r], r)
    return [out[k] for k in order]


def _ref(b) -> str:
    return f'{b["id"]}@{b["revision"]}'


def f_ref(k) -> str:
    return f"{k[0]}@{k[1]}"


def _blocked(rows) -> DeltaRefusal:
    items = "; ".join(f'{_ref(b)} {b["state"]} {b["code"]}' for b in rows)
    return DeltaRefusal("PACKAGE_BLOCKED", f"this project cannot be packaged complete: {items}; nothing was exported or saved. Correct the record, or select it explicitly to prepare a partial package that lists it as excluded")


def parse_exclusions(values) -> list:
    """'ID@REV' strings (repeated or comma-separated) -> sorted unique [(id, revision)]; anything else is refused (PACKAGE_EXCLUSION_INPUT)."""
    out = set()
    for v in values or []:
        for part in str(v).split(","):
            part = part.strip()
            if not part:
                continue
            m_ = re.fullmatch(r"([A-Z]{2}-\d{1,9})@(\d{1,9})", part)
            if not m_:
                raise DeltaRefusal("PACKAGE_EXCLUSION_INPUT", f"an excluded record must be written as ID@REVISION, not {part[:40]!r}; nothing was exported")
            out.add((m_.group(1), int(m_.group(2))))
    return sorted(out)


def check_exclusions(bl: list, exclude: list) -> list:
    """The exclusions as they go into the manifest, or a refusal: a selected record that does not block the package (PACKAGE_EXCLUSION_NOT_NEEDED),
    or a blocking record that was not selected (PACKAGE_BLOCKED)."""
    keys = {(b["id"], b["revision"]): b for b in bl}
    extra = [f"{i}@{r}" for i, r in exclude if (i, r) not in keys]
    if extra:
        raise DeltaRefusal("PACKAGE_EXCLUSION_NOT_NEEDED", f"{', '.join(extra)} can be packaged as it is or is not a member of this project; only a record that blocks the package can be excluded; nothing was exported")
    left = [b for k, b in keys.items() if k not in set(exclude)]
    if left:
        raise _blocked(left)
    return [{**{k: b[k] for k in EXCLUSION_FIELDS if k in b}, "selected_by": SELECTED_BY} for b in bl]


def _no_old_format_for_preparation(desk, what):
    from v9.delta import prep as PRP
    if PRP.status(desk.root):
        raise DeltaRefusal("PREPARATION_EXPORT_UNSUPPORTED", f"{what} cannot carry the research-preparation status; use the current project package (/3), which does. Nothing was exported")


QUOTATION_SEMANTICS = "yuclaw.payment-calendar/3"    # R03-41 wa: also declared for a carried /1 or /2 calendar whose 'from_per_to' rate its format does not declare


def _undeclared_quotation(records: list) -> list:
    """R03-41 wa: carried payment calendars (/1 or /2) with a rate stated 'from_per_to' that their format does not declare. Builds before R03-38
    multiply such a rate; the package must make every reader that does not honour the quotation refuse (required semantics), never replay it."""
    return [f'{r["id"]}@{r["revision"]}' for r in records if r.get("kind") == "SCHEDULE" and PC.undeclared_quotation(_cal(r["body"]))]


def quotation_report(records: list) -> list:
    """R03-42 wa (R0341-FX-01): for each carried /1 or /2 calendar whose stated 'from_per_to' quotation its format does not declare, the current
    reading (divided; the one the replay uses) and the pre-R03-38 reading (multiplied) as history only. The writer is not recorded."""
    from v9.delta import fxdisclose as FXD
    out = []
    for r in records:
        if r.get("kind") == "SCHEDULE":
            s_ = FXD.summary(r.get("body") or {})
            if s_:
                out.append(dict(s_, record=f'{r["id"]}@{r["revision"]}'))
    return out


def _no_old_format_for_quotation(records: list, what: str):
    q = _undeclared_quotation(records)
    if q:
        raise DeltaRefusal("PACKAGE_QUOTATION_CONTRACT", f"{', '.join(q)}: {what} cannot declare a rate quoted from_per_to (item currency per calendar currency, divided), and versions of YUCLAW before R03-38 would multiply it; use the current project package (/3), which declares it so that they refuse it. Nothing was exported")


def export(desk, rec: dict, ck: dict | None = None, *, _from3: bool = False, _exclude=()) -> bytes:
    from v9.delta import rproject as P
    if not _from3:
        _no_old_format_for_preparation(desk, "the /1 project package")
    excl = frozenset(_exclude)
    bl = [b for b in blockers(desk, rec, ck) if (b["id"], b["revision"]) not in excl]     # R03-40 wc: named, never a bare engine refusal or a silent gap
    if bl:
        raise _blocked(bl)
    members = (ck or rec)["body"]["members"]; records = _collect(desk, members, ck, excl); shelf = P.shelf_rows(desk, rec) if ck is None else []
    if not _from3:                                                          # R03-41 wa: the /1 and /2 formats cannot declare the quotation
        _no_old_format_for_quotation(records, "the /1 or /2 project package")
    if ck is not None:
        from v9.delta import pcheck as CK
        shelf = [dict(P.observe(desk, s["oid"], s.get("overrides")), shelf=s) for s in ck["body"].get("shelf") or []]
    project = {"id": rec["id"], "name": rec["name"], "revision": rec["revision"], "question": rec["body"]["question"], "cutoff": rec["body"]["cutoff"], "members": [{k: m.get(k) for k in ("kind", "id", "rev", "label")} for m in members], "notes": rec["body"]["notes"], "shelf": [{k: s.get(k) for k in ("oid", "label", "overrides", "digest")} for s in (ck or rec)["body"].get("shelf") or []], "checkpoint": (ck or {}).get("id"), "is_owner_decision": False}
    reqs = _requirements(records, shelf); replay = _replay_for(records)
    parts = {"project.json": _j({"schema": COMPONENTS["project.json"], "project": project}), "records.json": _j({"schema": COMPONENTS["records.json"], "records": records}), "replay.json": _j({"schema": COMPONENTS["replay.json"], "expected": replay}), "evidence.json": _j({"schema": PS.SCHEMA, "requirements": reqs, "omission_rule": "documents are referenced by content hash; none is included. Supply your own copy to check it.", "rights": "REFERENCE_ONLY", "note": "source checks are separate from arithmetic replay"})}
    bad = sorted(set(R.authority_fields(json.loads(parts["project.json"]))) | set(R.authority_fields(json.loads(parts["records.json"]))))
    if bad:
        raise DeltaRefusal("PACKAGE_AUTHORITY", f"authority-like fields cannot be exported: {bad[:5]}")
    paths = _sanitize_paths(json.loads(parts["project.json"])) + _sanitize_paths(json.loads(parts["records.json"]))
    if paths:
        raise DeltaRefusal("PACKAGE_PATH", f"local absolute paths cannot be exported: {paths[:3]}")
    manifest = {"schema": SCHEMA, "project": {"id": rec["id"], "revision": rec["revision"]}, "checkpoint": (ck or {}).get("id"), "components": {k: {"schema": COMPONENTS[k], "sha256": _sha(v)} for k, v in parts.items()}, "reference_only": True, "note": "reference-only draft research; no approvals, no source bytes"}
    bio = io.BytesIO()
    with zipfile.ZipFile(bio, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in [("MANIFEST.json", _j(manifest))] + sorted(parts.items()):
            zi = zipfile.ZipInfo(name, date_time=ZDT); zi.compress_type = zipfile.ZIP_DEFLATED; z.writestr(zi, data)
    return bio.getvalue()


def open_package(data: bytes) -> tuple:
    if len(data) > MAX_BYTES:
        raise DeltaRefusal("PACKAGE_TOO_LARGE", f"above {MAX_BYTES} bytes")
    try:
        z = _ISO.open_zip(data)
        names = z.namelist(); infos = z.infolist()
    except zipfile.BadZipFile:
        raise DeltaRefusal("PACKAGE_INVALID", "not a readable package (truncated or not a zip)") from None
    if sum(i.file_size for i in infos) > MAX_UNCOMPRESSED:
        raise DeltaRefusal("PACKAGE_TOO_LARGE", "uncompressed size too large")
    if any(n.startswith("/") or ".." in n for n in names):
        raise DeltaRefusal("PACKAGE_INVALID", "unsafe path in package")
    if "MANIFEST.json" not in names:
        raise DeltaRefusal("PACKAGE_INVALID", "no MANIFEST.json")
    try:
        m = json.loads(z.read("MANIFEST.json"))
    except (ValueError, zipfile.BadZipFile) as exc:
        raise DeltaRefusal("PACKAGE_INVALID", f"manifest unreadable: {type(exc).__name__}") from None
    if m.get("schema") != SCHEMA:
        raise DeltaRefusal("PACKAGE_SCHEMA_UNSUPPORTED", f"this reader understands {SCHEMA} only, not {m.get('schema')!r}; nothing was imported")
    if set(m) - MANIFEST_FIELDS:
        raise DeltaRefusal("PACKAGE_SCHEMA_UNSUPPORTED", f"unexpected manifest fields: {sorted(set(m) - MANIFEST_FIELDS)}")
    parts = {}
    for name, schema in COMPONENTS.items():
        c = m.get("components", {}).get(name)
        if not c or name not in names:
            raise DeltaRefusal("PACKAGE_COMPONENT_MISSING", name)
        if c.get("schema") != schema:
            raise DeltaRefusal("PACKAGE_SCHEMA_UNSUPPORTED", f"{name}: {c.get('schema')!r}")
        try:
            b = z.read(name)
        except (zipfile.BadZipFile, KeyError) as exc:
            raise DeltaRefusal("PACKAGE_INVALID", f"{name} unreadable: {type(exc).__name__}") from None
        if _sha(b) != c["sha256"]:
            raise DeltaRefusal("PACKAGE_COMPONENT_CHANGED", f"{name} does not match its manifest hash")
        parts[name] = json.loads(b)
    for name, o in parts.items():                                              # R03-49 wp (R0349-WP-AUTH-01): /1 now refuses authority-shaped content as /2 and /3 do
        bad = R.authority_fields(o)
        if bad:
            raise DeltaRefusal("PACKAGE_AUTHORITY", f"{name}: authority-like fields are refused, never imported: {bad[:3]}")
    return m, parts


def verify(data: bytes, *, excluded=()) -> dict:
    """Recomputes every record in the package with no desk and no network. REPRODUCED means the arithmetic reproduced; source availability is reported by `sources`, separately. Never raises for a bad package: it returns the refusal.
    R03-40 wc: `excluded` ((id, revision) pairs a /3 manifest declares excluded, read by open_package3) are reported as excluded, not missing; nothing is calculated from them."""
    try:
        m, parts = open_package(data)
    except DeltaRefusal as exc:
        return {"status": "REFUSED", "code": exc.code, "reason": str(exc)}
    recs = parts["records.json"]["records"]; exp = parts["replay.json"]["expected"]; proj = parts["project.json"]["project"]; missing = []
    keys = {(r["kind"], r["id"], r["revision"]) for r in recs}; ex = set(excluded)
    for mm in proj["members"]:
        k = {"SCHEDULE": "SCHEDULE", "BRIDGE": "BRIDGE", "RECON": "RECONCILIATION", "FRONTIER": "FRONTIER", "WORKPLAN": "WORKPLAN"}.get(mm["kind"])
        if (mm["id"], mm.get("rev")) in ex or (mm.get("rev") is None and any(i == mm["id"] for i, _ in ex)):
            continue
        if k and not any(x[0] == k and x[1] == mm["id"] and (mm.get("rev") is None or x[2] == mm["rev"]) for x in keys):
            missing.append(f'{mm["kind"]} {mm["id"]}')
    if missing:
        return {"status": "NOT_REPRODUCED", "code": "PROJECT_OBJECT_MISSING", "missing": missing, "reason": "a required project object is absent from the package"}
    try:
        again = _replay_for(recs)
    except DeltaRefusal as exc:
        return {"status": "NOT_REPRODUCED", "code": exc.code, "reason": str(exc)}
    diffs = []
    for sec in exp:
        for k, v in exp[sec].items():
            if again.get(sec, {}).get(k) != v:
                diffs.append({"section": sec, "key": k, "expected": v, "got": again.get(sec, {}).get(k)})
    from v9.delta import fxdisclose as FXD
    return {"quotation_not_declared": quotation_report(recs), "input_notes": FXD.input_notes_report(recs), "status": "REPRODUCED" if not diffs else "NOT_REPRODUCED", "code": None if not diffs else "ARITHMETIC_DIFFERS", "differences": diffs, "counts": {k: len(v) for k, v in exp.items()}, "project": {"id": proj["id"], "revision": proj["revision"], "checkpoint": proj.get("checkpoint")}, "source_check": "separate: run project-sources"}


def sources(data: bytes, evidence_dir=None) -> dict:
    """Checks supplied files against the package's requirements. Separate from arithmetic; imports nothing and contacts nothing."""
    try:
        _m, parts = open_package(data)
    except DeltaRefusal as exc:
        return {"status": "REFUSED", "code": exc.code, "reason": str(exc)}
    files = PS.scan_dir(evidence_dir)["files"] if evidence_dir else {}
    return PS.check_requirements(parts["evidence.json"]["requirements"], files) | {"status": "CHECKED"}


# ---------------------------------------------------------------- R03-14 W9: schema /2 — financing records and source-context requirements
SCHEMA2 = "yuclaw.project.package/2"
COMPONENTS2 = dict(COMPONENTS, **{"financing.json": "yuclaw.project.package.financing/1", "context.json": "yuclaw.project.package.context/1"})
READ_RULES = {SCHEMA: "read: calendars, bridges, explorations and work plans are replayed; it carries no financing records and no context requirements (reported as not in this format)",
              SCHEMA2: "read: everything in /1, plus financing alternatives, comparisons, witnesses and context bindings; context requirements are rechecked on supplied bytes"}
FIN_KINDS = ("FINANCING", "FIN_COMPARISON", "WITNESS", "CONTEXT_BINDING", "SUPPORT_PACKET")
AUTHENTICITY = "UNSIGNED: the hashes are self-consistent integrity metadata; they do not establish who made this package or what they intended"


def _fin_records(desk, pid: str) -> list:
    st = R.ResearchStore(desk.root); out = []; seen = set()

    def take(r):
        k = (r["kind"], r["id"], r["revision"])
        if k not in seen:
            seen.add(k); out.append({"kind": r["kind"], "id": r["id"], "revision": r["revision"], "name": r["name"], "body": r["body"]})
    for kind in FIN_KINDS:
        for r in st.current(kind):
            if r["body"].get("project") != pid:
                continue
            take(r)
            if kind == "FIN_COMPARISON":
                take(st.get(r["body"]["calendar"]["id"], r["body"]["calendar"]["rev"]))
                for a in r["body"]["alternatives"]:
                    take(st.get(a["id"], a["rev"]))
            if kind == "WITNESS":
                take(st.get(r["body"]["calendar"]["id"], r["body"]["calendar"]["rev"])); take(st.get(r["body"]["witness_calendar"]["id"], r["body"]["witness_calendar"]["rev"]))
                for a in r["body"]["alternatives"]:
                    take(st.get(a["id"], a["rev"]))
    for r in st.current("NOTE"):
        if r["body"].get("schema") == "yuclaw.financing-brief-ref/1" and r["body"].get("project") == pid:
            take(r)
    return out


def _expected_context(b: dict) -> dict:
    """The context the binding states, as a request: what the package asserts about that cell."""
    f = b["fields"]; v = lambda k: (f.get(k) or {}).get("value") if (f.get(k) or {}).get("state") in ("SUPPORTED", "CHOSEN_FROM_ALTERNATIVES", "ASSUMED") else None
    req = {}
    if v("currency"):
        req["currency"] = v("currency")
    if v("reporting_entity"):
        name = (b.get("entity_map") or {}).get(v("reporting_entity"))
        if name:
            req["entity"] = {"name": name, "consolidation": v("consolidation") or "CONSOLIDATED"} | ({"member": name} if v("consolidation") == "ENTITY_SPECIFIC" else {})
    if v("period_kind") == "INSTANT" and v("measurement_date"):
        req["period"] = {"type": "POINT", "end": v("measurement_date")}
    elif v("period_kind") == "DURATION" and v("duration_end"):
        req["period"] = {"type": "DURATION", "end": v("duration_end")} | ({"start": v("duration_start")} if v("duration_start") else {})
    if v("payment_bucket"):
        req["payment_bucket"] = v("payment_bucket")
    if v("concept"):
        req["measure"] = v("concept")
    return req


def _context_requirements(fin: list) -> list:
    from v9.delta import ctxbind as CB
    out = []
    for r in fin:
        if r["kind"] != "CONTEXT_BINDING":
            continue
        b = r["body"]; req = _expected_context(b)
        out.append({"id": f'{r["id"]}@{r["revision"]}', "binding": {"id": r["id"], "rev": r["revision"]}, "locator": b["locator"], "expected": req, "choices": b.get("choices") or {}, "assumptions": b.get("assumptions") or {}, "entity_map": b.get("entity_map") or {},
                    "bound_fields": {k: {kk: vv for kk, vv in v.items() if kk in ("value", "origin", "state")} for k, v in b["fields"].items()},
                    "exported_result": "MATCHED" if not req else None, "checker": {"name": "ctxbind.check + evidence.quantity_check", "schema": CB.CHECK_SCHEMA}, "rights": "REFERENCE_ONLY", "included": False})
    return out


def export2(desk, rec: dict, ck: dict | None = None, *, _from3: bool = False, _exclude=()) -> bytes:
    """Schema /2 when the project has financing or context records; otherwise the unchanged /1 package."""
    if not _from3:
        _no_old_format_for_preparation(desk, "the /2 project package")
    fin = _fin_records(desk, rec["id"])
    if not fin:
        return export(desk, rec, ck, _from3=_from3, _exclude=_exclude)
    from v9.delta import ctxbind as CB, financing as FN
    for r in fin:
        if r["kind"] == "CONTEXT_BINDING" and r["body"]["locator"]["doc_sha256"]:
            q = _expected_context(r["body"])
            if q:
                from v9.delta import srcindex as SI
                op = SI.open_verified(desk.root, r["body"]["locator"]["doc_sha256"])
                r["_check"] = CB.check(r["body"], q, op.get("raw") if op else None)["state"] if op else "NOT_CHECKED"
    base = open_package(export(desk, rec, ck, _from3=_from3, _exclude=_exclude))[1]   # R03-23 (D23-13): keep the internal flag on this path too
    ctx = _context_requirements(fin)
    for c in ctx:
        rr = next((r for r in fin if r["kind"] == "CONTEXT_BINDING" and r["id"] == c["binding"]["id"] and r["revision"] == c["binding"]["rev"]), {})
        c["exported_result"] = {"SUPPORTED": "MATCHED"}.get(rr.get("_check"), rr.get("_check") or "NOT_CHECKED")
    for r in fin:
        r.pop("_check", None)
    replay = base["replay.json"]["expected"]; replay["financing"] = _fin_replay(fin)
    proj = base["project.json"]
    parts = {"project.json": _j(proj), "records.json": _j(base["records.json"]), "replay.json": _j({"schema": COMPONENTS["replay.json"], "expected": replay}), "evidence.json": _j(base["evidence.json"]),
             "financing.json": _j({"schema": COMPONENTS2["financing.json"], "records": fin, "engine": FN.ENGINE}), "context.json": _j({"schema": COMPONENTS2["context.json"], "requirements": ctx, "rule": "the recipient's verifier reruns the current checker on supplied bytes; the exported_result label is not trusted"})}
    for k in ("financing.json", "context.json"):
        o = json.loads(parts[k]); bad = R.authority_fields(o); paths = _sanitize_paths(o)
        if bad or paths:
            raise DeltaRefusal("PACKAGE_AUTHORITY" if bad else "PACKAGE_PATH", f"{k}: refused {bad[:3] or paths[:3]}")
    manifest = {"schema": SCHEMA2, "project": {"id": rec["id"], "revision": rec["revision"]}, "checkpoint": (ck or {}).get("id"), "components": {k: {"schema": COMPONENTS2[k], "sha256": _sha(v)} for k, v in parts.items()}, "reference_only": True, "note": "reference-only draft research; no approvals, no source bytes; " + AUTHENTICITY}
    bio = io.BytesIO()
    with zipfile.ZipFile(bio, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in [("MANIFEST.json", _j(manifest))] + sorted(parts.items()):
            zi = zipfile.ZipInfo(name, date_time=ZDT); zi.compress_type = zipfile.ZIP_DEFLATED; z.writestr(zi, data)
    return bio.getvalue()


def _fin_cal(records, cid, rev):
    r = next((x for x in records if x["kind"] == "SCHEDULE" and x["id"] == cid and x["revision"] == rev), None)
    return None if r is None else _cal(r["body"])


def _fin_alt(records, aid, rev):
    from v9.delta import financing as FN
    r = next((x for x in records if x["kind"] == "FINANCING" and x["id"] == aid and x["revision"] == rev), None)
    if r is None:
        return None
    b = {k: v for k, v in r["body"].items() if k not in ("project", "preview_digest")}; b["id"] = aid
    return b


def _fin_replay(fin: list) -> dict:
    from v9.delta import financing as FN
    out = {}
    for r in fin:
        key = f'{r["kind"]}:{r["id"]}@{r["revision"]}'
        try:
            if r["kind"] == "FIN_COMPARISON":
                b = r["body"]; cal = _fin_cal(fin, b["calendar"]["id"], b["calendar"]["rev"]); alts = [_fin_alt(fin, a["id"], a["rev"]) for a in b["alternatives"]]
                if cal is None or any(a is None for a in alts):
                    out[key] = {"state": "COMPONENT_MISSING"}; continue
                res = FN.compare(cal, alts, question=b["question"], basis=b.get("basis"))
                out[key] = {"result_digest": res["result_digest"], "statuses": {c["id"]: c.get("status") for c in res["columns"]}}
            elif r["kind"] == "WITNESS":
                b = r["body"]; cal = _fin_cal(fin, b["calendar"]["id"], b["calendar"]["rev"]); alts = [_fin_alt(fin, a["id"], a["rev"]) for a in b["alternatives"]]
                if cal is None or any(a is None for a in alts):
                    out[key] = {"state": "COMPONENT_MISSING"}; continue
                for a in alts:
                    cal["items"] += FN._items_for(a, FN.preview(a), True, cal.get("horizon_end"))
                again = PC.run(cal); out[key] = {"result_digest": again["result"]["result_digest"], "status": again["status"]}
            elif r["kind"] == "FINANCING":
                b = {k: v for k, v in r["body"].items() if k not in ("project", "preview_digest")}; b["id"] = r["id"]; out[key] = {"preview_digest": FN.preview(b)["preview_digest"]}
        except DeltaRefusal as exc:
            out[key] = {"state": "REFUSED", "code": exc.code}
    return out


def open_package2(data: bytes) -> tuple:
    """Reads /1 and /2. Unknown schemas, unknown manifest fields, missing or changed components are refused, never dropped."""
    if len(data) > MAX_BYTES:
        raise DeltaRefusal("PACKAGE_TOO_LARGE", f"above {MAX_BYTES} bytes")
    try:
        z = _ISO.open_zip(data); names = z.namelist(); infos = z.infolist()
    except zipfile.BadZipFile:
        raise DeltaRefusal("PACKAGE_INVALID", "not a readable package (truncated or not a zip)") from None
    if sum(i.file_size for i in infos) > MAX_UNCOMPRESSED:
        raise DeltaRefusal("PACKAGE_TOO_LARGE", "uncompressed size too large")
    if any(n.startswith("/") or ".." in n or "\\" in n for n in names):
        raise DeltaRefusal("PACKAGE_INVALID", "unsafe path in package")
    if len(names) != len(set(names)):
        raise DeltaRefusal("PACKAGE_INVALID", "duplicate member names")
    try:
        m = json.loads(z.read("MANIFEST.json"))
    except (KeyError, ValueError, zipfile.BadZipFile):
        raise DeltaRefusal("PACKAGE_INVALID", "no readable MANIFEST.json") from None
    if m.get("schema") == SCHEMA:
        return open_package(data) + (SCHEMA,)
    if m.get("schema") != SCHEMA2:
        raise DeltaRefusal("PACKAGE_SCHEMA_UNSUPPORTED", f"this reader understands {SCHEMA} and {SCHEMA2}, not {m.get('schema')!r}; nothing was imported")
    if set(m) - MANIFEST_FIELDS:
        raise DeltaRefusal("PACKAGE_SCHEMA_UNSUPPORTED", f"unexpected manifest fields: {sorted(set(m) - MANIFEST_FIELDS)}")
    extra = sorted(set(m.get("components") or {}) - set(COMPONENTS2))
    if extra:
        raise DeltaRefusal("PACKAGE_SCHEMA_UNSUPPORTED", f"unknown required components {extra}; nothing was imported")
    parts = {}
    for name, schema in COMPONENTS2.items():
        c = (m.get("components") or {}).get(name)
        if not c or name not in names:
            raise DeltaRefusal("PACKAGE_COMPONENT_MISSING", name)
        if c.get("schema") != schema:
            raise DeltaRefusal("PACKAGE_SCHEMA_UNSUPPORTED", f"{name}: {c.get('schema')!r}")
        b = z.read(name)
        if _sha(b) != c["sha256"]:
            raise DeltaRefusal("PACKAGE_COMPONENT_CHANGED", f"{name} does not match its manifest hash")
        parts[name] = json.loads(b)
        if parts[name].get("schema") != schema:
            raise DeltaRefusal("PACKAGE_SCHEMA_UNSUPPORTED", f"{name} declares {parts[name].get('schema')!r}")
    import re as _re
    ABS = _re.compile(r"^(?:/(?:etc|var|usr|root|opt|srv|mnt|media|proc|sys|dev|run|home|Users|tmp|private)(?:/|$)|[A-Za-z]:\\)")
    def abs_paths(o, at="$"):
        if isinstance(o, dict):
            return [x for k, v in o.items() for x in abs_paths(v, f"{at}.{k}")]
        if isinstance(o, list):
            return [x for i, v in enumerate(o) for x in abs_paths(v, f"{at}[{i}]")]
        return [at] if isinstance(o, str) and ABS.match(o) else []
    for name, o in parts.items():
        ap = abs_paths(o)
        if ap:
            raise DeltaRefusal("PACKAGE_PATH", f"{name}: local absolute paths are refused and never read: {ap[:3]}")
    CTX_FIELDS = {"id", "binding", "locator", "expected", "choices", "assumptions", "entity_map", "bound_fields", "exported_result", "checker", "rights", "included"}
    for c in parts["context.json"].get("requirements") or []:
        extra = sorted(set(c) - CTX_FIELDS)
        if extra:
            raise DeltaRefusal("PACKAGE_SCHEMA_UNSUPPORTED", f"context.json: unknown requirement fields {extra}; nothing was imported")
    for name, o in parts.items():
        bad = R.authority_fields(o)
        if bad:
            raise DeltaRefusal("PACKAGE_AUTHORITY", f"{name}: authority-like fields are refused, never imported: {bad[:3]}")
        p = _sanitize_paths(o)
        if p:
            raise DeltaRefusal("PACKAGE_PATH", f"{name}: local absolute paths are refused: {p[:3]}")
    return m, parts, SCHEMA2


def verify2(data: bytes, evidence_dir=None, *, excluded=()) -> dict:
    """Five separate claims: package integrity, arithmetic reproduction, source-byte availability, locator resolution and typed-context agreement.
    No network, no model call, no command; nothing is imported. The typed context is rechecked with the current checker on supplied bytes; an exported label is not trusted."""
    out = {"schema": "yuclaw.project-package-verification/2", "network": "NOT_USED", "execution": "NONE", "authority_imported": "NONE", "authenticity": AUTHENTICITY}
    try:
        m, parts, schema = open_package2(data)
    except DeltaRefusal as exc:
        return out | {"integrity": {"state": "REFUSED", "code": exc.code, "reason": str(exc)}, "arithmetic": {"state": "NOT_RUN"}, "source_bytes": {"state": "NOT_RUN"}, "locators": {"state": "NOT_RUN"}, "typed_context": {"state": "NOT_RUN"}}
    out["package_schema"] = schema; out["read_rule"] = READ_RULES[schema]; out["integrity"] = {"state": "SELF_CONSISTENT", "note": "every component matches its manifest hash; this is not a signature"}
    pj_ = (parts.get("project.json") or {}).get("project") or {}                 # R03-43 xe: what the chronology result is stated against
    out["as_of"] = {"checkpoint": m.get("checkpoint") or pj_.get("checkpoint"), "cutoff": pj_.get("cutoff"), "project": {"id": pj_.get("id"), "revision": pj_.get("revision")}}
    v1 = verify(_as_v1(m, parts) if schema == SCHEMA2 else data, excluded=excluded)
    out["quotation_not_declared"] = v1.get("quotation_not_declared") or []        # R03-42 wa (R0341-FX-01): the recipient sees both readings
    out["input_notes"] = v1.get("input_notes") or []                          # R03-43 xc (WA-D4/WA-D5): the item-unit / conflicting-rate notes travel with the values
    fin_exp = (parts["replay.json"]["expected"].get("financing") or {}) if schema == SCHEMA2 else {}
    fin_diff = []
    if schema == SCHEMA2:
        again = _fin_replay(parts["financing.json"]["records"])
        for k, v in fin_exp.items():
            if again.get(k) != v:
                fin_diff.append({"key": k, "expected": v, "got": again.get(k)})
        from v9.delta import workspace as _w
        for r in parts["financing.json"]["records"]:
            if r["kind"] == "FIN_COMPARISON":
                key = f'FIN_COMPARISON:{r["id"]}@{r["revision"]}'; stored = r["body"]["result"]; saved = stored.get("result_digest")
                if (again.get(key) or {}).get("result_digest") != saved:
                    fin_diff.append({"key": key, "what": "the comparison's stored result does not reproduce from its stored inputs", "stored": saved, "got": (again.get(key) or {}).get("result_digest")})
                try:
                    own = _w.digest({k: stored[k] for k in ("basis", "columns", "differences_vs_baseline")})
                except KeyError:
                    own = None
                if own != saved:                                            # the stored content was edited while its digest field was kept
                    fin_diff.append({"key": key, "what": "the comparison's stored content does not match its own digest field", "stored": saved, "content_digest": own})
    st = "REPRODUCED" if v1.get("status") == "REPRODUCED" and not fin_diff else "NOT_REPRODUCED"
    miss = [{"section": "project", "key": m_, "code": "PROJECT_OBJECT_MISSING", "what": f"{m_}: a member of the project that is not in this package and is not declared excluded; nothing was calculated from it"} for m_ in v1.get("missing") or []]   # R03-42 wi (R0342-WI-09)
    out["arithmetic"] = {"state": st, "project_records": v1.get("status"), "financing": "NOT_IN_THIS_PACKAGE_FORMAT" if schema == SCHEMA else ("REPRODUCED" if not fin_diff else "NOT_REPRODUCED"), "differences": miss + (v1.get("differences") or []) + fin_diff}
    if v1.get("code") and v1.get("status") != "REPRODUCED":
        out["arithmetic"]["code"] = v1["code"]
    files = PS.scan_dir(evidence_dir)["files"] if evidence_dir else {}
    src = PS.check_requirements(parts["evidence.json"]["requirements"], files)
    ctx_reqs = parts["context.json"]["requirements"] if schema == SCHEMA2 else []
    rows = []
    from v9.delta import ctxbind as CB, tables as TB
    for c in ctx_reqs:
        sha = c["locator"]["doc_sha256"]; f = files.get(sha); row = {"id": c["id"], "doc_sha256": sha, "exported_result": c.get("exported_result")}
        if f is None:
            offered = any(x_["name"] for x_ in files.values()) and False
            rows.append(row | {"bytes": "SOURCE_MISSING", "locator": "NOT_CHECKED", "context": "NOT_CHECKED", "why": "the exact document was not supplied"}); continue
        row["bytes"] = "AVAILABLE"
        if f["raw"].startswith(b"%PDF"):
            rows.append(row | {"locator": "NOT_CHECKED", "context": "NOT_CHECKED", "why": "this source format cannot be rechecked by the table checker"}); continue
        try:
            prop = CB.propose(f["raw"], c["locator"]["table"], c["locator"]["row"], c["locator"]["col"])
        except DeltaRefusal as exc:
            rows.append(row | {"locator": "LOCATOR_MISSING", "context": "NOT_CHECKED", "why": str(exc)}); continue
        row["locator"] = "LOCATED" if (prop["locator"].get("row_label") == c["locator"].get("row_label") and prop["locator"].get("headers") == c["locator"].get("headers")) else "LOCATOR_MISMATCH"
        again = CB.draft(prop, c.get("choices") or {}, c.get("assumptions") or {}, entity_map=c.get("entity_map") or {})
        drift = sorted(k for k, v in (c.get("bound_fields") or {}).items() if {kk: vv for kk, vv in again["fields"].get(k, {}).items() if kk in ("value", "origin", "state")} != v)
        chk = CB.check(again, c.get("expected") or {}, f["raw"])
        indep = {"SUPPORTED": "MATCHED"}.get(chk["state"], chk["state"])
        row |= {"context": indep, "conflicts": chk["conflicts"], "not_checked": chk["not_checked"], "fields_differing_from_source": drift, "exported_label_trusted": False,
                "exported_label_agrees": c.get("exported_result") == indep, "check_digest": chk["check_digest"]}
        rows.append(row)
    states = {r_["context"] for r_ in rows}
    n_req = src["requirements"] + len(rows); n_att = src["attached_bytes"] + sum(1 for r_ in rows if r_["bytes"] == "AVAILABLE")
    sb = "NO_REQUIREMENTS" if n_req == 0 else ("MISMATCH" if src["mismatches"] else ("COMPLETE" if n_att == n_req else ("NONE_ATTACHED" if n_att == 0 else "INCOMPLETE")))
    out["source_bytes"] = {"state": sb, "requirements": n_req, "attached": n_att, "mismatches": src["mismatches"], "context_documents": {r_["id"]: r_["bytes"] for r_ in rows}}
    lstates = [r_["locator"] for r_ in rows] + [r_["state"] for r_ in src["rows"]]
    out["locators"] = {"state": "NOT_CHECKED" if (not lstates or n_att == 0) else ("ALL_LOCATED" if all(r_["locator"] == "LOCATED" for r_ in rows) and src["located"] == src["requirements"] else ("LOCATOR_MISMATCH" if any(r_["locator"] in ("LOCATOR_MISMATCH", "LOCATOR_MISSING") for r_ in rows) else "INCOMPLETE")), "evidence_rows": [{"id": r_["id"], "state": r_["state"]} for r_ in src["rows"]], "context_rows": {r_["id"]: r_["locator"] for r_ in rows}}
    out["typed_context"] = {"state": "NOT_IN_THIS_PACKAGE_FORMAT" if schema == SCHEMA else ("NO_CONTEXT_REQUIREMENTS" if not rows else ("CONFLICT" if "CONFLICT" in states else ("NOT_CHECKED" if states <= {"NOT_CHECKED"} else ("MATCHED" if states == {"MATCHED"} else "PARTLY_CHECKED")))), "rows": rows,
                            "rule": "rechecked with the current checker on the supplied bytes; an exported MATCHED label is reported but never used"}
    out["recipient_note"] = "saving anything from this package on your desk creates a new local draft; no owner decision travels with it"
    return out


def _as_v1(m, parts) -> bytes:
    """The /1 view of a /2 package (same project components), used only to reuse the /1 arithmetic replay unchanged."""
    m1 = {k: v for k, v in m.items() if k != "components"} | {"schema": SCHEMA, "components": {k: v for k, v in m["components"].items() if k in COMPONENTS}}
    rp = dict(parts["replay.json"]); rp["expected"] = {k: v for k, v in rp["expected"].items() if k != "financing"}
    ps = {"project.json": _j(parts["project.json"]), "records.json": _j(parts["records.json"]), "replay.json": _j(rp), "evidence.json": _j(parts["evidence.json"])}
    m1["components"] = {k: {"schema": COMPONENTS[k], "sha256": _sha(v)} for k, v in ps.items()}
    bio = io.BytesIO()
    with zipfile.ZipFile(bio, "w") as z:
        for name, data in [("MANIFEST.json", _j(m1))] + sorted(ps.items()):
            z.writestr(name, data)
    return bio.getvalue()


# ---------------------------------------------------------------- R03-15 S5: schema /3 — funding plans, citation associations, fork lineage
SCHEMA3 = "yuclaw.project.package/3"
COMPONENTS3 = dict(COMPONENTS2, **{"plans.json": "yuclaw.project.package.plans/1", "citations.json": "yuclaw.project.package.citations/1", "lineage.json": "yuclaw.project.package.lineage/1"})
MANIFEST_FIELDS3 = MANIFEST_FIELDS | {"required_semantics", "registry", "research_preparation"}
REQUIRED_SEMANTICS = ("yuclaw.fplan-semantics/1", "yuclaw.citation-context/1", "yuclaw.record-type-registry/1", "yuclaw.fork-transaction/1")
# R03-16: semantics this reader implements. A package declares semantics/2 ONLY when it carries a semantics/2 plan: an unchanged
# R03-15 reader checks this list and refuses explicitly (instead of replaying the plan under semantics/1 and dropping meaning).
SEMANTICS_IMPLEMENTED = REQUIRED_SEMANTICS + ("yuclaw.fplan-semantics/2", "yuclaw.project-package-drafts/16", "yuclaw.source-revision-semantics/2", "yuclaw.funding-brief/1")   # R03-16B-FIX: the last two
SOURCE_STATUS_SEMANTICS = "yuclaw.package-source-status/1"
SEMANTICS_IMPLEMENTED += (SOURCE_STATUS_SEMANTICS,)
SEMANTICS_IMPLEMENTED += ("yuclaw.fplan-semantics/3",)          # R03-22 W01: financing-action amount provenance; older readers refuse it
SEMANTICS_IMPLEMENTED += ("yuclaw.fplan-semantics/4",)
SEMANTICS_IMPLEMENTED += ("yuclaw.fplan-semantics/4.1",)        # R03-49 wf: saved reading rules (allocation, same-day reading, FX); older readers refuse the package
SEMANTICS_IMPLEMENTED += ("yuclaw.payment-calendar/2",)        # R03-34 W03: an exact payment calendar is carried; older readers refuse the package before any replay          # R03-32 W01: the exact calculation contract; older readers refuse it before any replay
PREPARATION_SEMANTICS = "yuclaw.research-preparation/1"            # R03-23: research-preparation status travels with the package; older readers refuse it
SEMANTICS_IMPLEMENTED += (PREPARATION_SEMANTICS,)
ETF_RETURN_CMP_SEMANTICS = "yuclaw.etf-return-comparison/1"           # R03-26 W01: saved ETF return comparisons travel in drafts16; older readers refuse them
SEMANTICS_IMPLEMENTED += (ETF_RETURN_CMP_SEMANTICS,)
DATED_EVIDENCE_SEMANTICS = "yuclaw.dated-evidence/1"                  # R03-37 W04: dated events and listing lines; older readers refuse them
SEMANTICS_IMPLEMENTED += (DATED_EVIDENCE_SEMANTICS,)
# R03-28 W01: earlier plan versions that a carried saved run, saved brief or derived draft is pinned to travel in plans.json under
# "historical_revisions" (with the association revisions they cite, "historical_contexts", and any pin that could not be carried,
# "historical_missing"). The current plans stay in "records". A package with any of these declares HISTORY_SEMANTICS, so an older reader
# refuses it explicitly instead of replaying a run against the wrong version. A listed-domain inverse draft declares LIST_SEMANTICS.
HISTORY_SEMANTICS = "yuclaw.project-package-history/1"
LIST_SEMANTICS = "yuclaw.inverse-listed-domain/1"
HISTORY_KEYS = ("historical_revisions", "historical_contexts", "historical_missing")
STEP_SEMANTICS = "yuclaw.inverse-step-domain/1"                     # R03-37 W02: an inverse search with a permitted step; older readers refuse the package
SEMANTICS_IMPLEMENTED += (HISTORY_SEMANTICS, LIST_SEMANTICS, STEP_SEMANTICS)
CONTENT_SEMANTICS = ("yuclaw.content-review-item/1", "yuclaw.content-decision-receipt/1")      # R03-37 W03: reviewed texts and their decision receipts; older readers refuse them
SEMANTICS_IMPLEMENTED += CONTENT_SEMANTICS
SEMANTICS_IMPLEMENTED += (EXCLUSIONS_SEMANTICS,)
SEMANTICS_IMPLEMENTED += ("yuclaw.payment-calendar/3", "yuclaw.payment-calendar/4")        # R03-40 wc (R0340-WC-P1): a calendar with an honoured 'from_per_to' quotation; older readers refuse                    # R03-40 wc: a partial package (explicit exclusions); older readers refuse it
MANIFEST_FIELDS3 = MANIFEST_FIELDS3 | {"completeness", "exclusions"}   # R03-40 wc: accepted only with EXCLUSIONS_SEMANTICS declared (open_package3)
DRAFTS16 = "drafts16.json"; DRAFTS16_SCHEMA = "yuclaw.project.package.drafts16/1"
D16_ONLY_SEMANTICS = ("yuclaw.project-package-drafts/16", "yuclaw.source-revision-semantics/2", "yuclaw.funding-brief/1", ETF_RETURN_CMP_SEMANTICS, DATED_EVIDENCE_SEMANTICS, CONTENT_SEMANTICS[0])   # R03-43 xe: declared by export3 only from drafts16 records
DRAFT16_KINDS = ("SOURCE_REVISION", "SENSITIVITY", "ETF_HOLDINGS", "COMPANY_LINK")
UNDATED_SEMANTICS = "yuclaw.fplan-undated-bounds/1"                      # R03-49 wx: stated bounds of undated receipts saved on a /4.1 plan
SEMANTICS_IMPLEMENTED += (UNDATED_SEMANTICS,)
FTERMS_SEMANTICS = "yuclaw.plan-financing-terms/1"                       # R03-49 wd: saved financing terms of a plan version; older readers refuse it
SEMANTICS_IMPLEMENTED += (FTERMS_SEMANTICS,)
D16_ONLY_SEMANTICS += (FTERMS_SEMANTICS,)
READ_RULES[SCHEMA3] = "read: everything in /2, plus funding plans (replayed), citation-context associations (rechecked on supplied bytes; labels are the author's assertions) and fork lineage"


def _registry_ok(records):
    from v9.delta import rtypes as RT
    bad = [(r["kind"], r["id"]) for r in records if RT.rule(r["kind"]) != "COPY"]
    if bad:
        raise DeltaRefusal("PACKAGE_TYPE", f"record types that may not travel in a package (registry rule is not COPY): {bad[:4]}")


def _plan_records(desk, pid):
    st = R.ResearchStore(desk.root)
    return [{"kind": r["kind"], "id": r["id"], "revision": r["revision"], "name": r["name"], "body": {k: v for k, v in r["body"].items() if k != "project"}} for r in st.current("FUNDING_PLAN") if r["body"].get("project") == pid]


def _citation_records(desk, pid):
    from v9.delta import citectx as CX
    st = R.ResearchStore(desk.root); out = []
    for r in st.current("CITATION_CONTEXT"):
        if r["body"].get("project") != pid:
            continue
        b = st.get(r["body"]["binding"]["id"], r["body"]["binding"]["rev"])
        res = CX.check(desk, r)
        out.append({"kind": r["kind"], "id": r["id"], "revision": r["revision"], "name": r["name"], "body": {k: v for k, v in r["body"].items() if k not in ("project",)},
                    "binding_record": {"kind": b["kind"], "id": b["id"], "revision": b["revision"], "body": {k: v for k, v in b["body"].items() if k != "project"}}, "author_state": res["state"]})
    return out


def _pins(d16: list, plans: list) -> dict:
    """(plan id, revision) -> the carried records pinned to it: saved sensitivity runs, saved plan briefs and derived drafts (from_record)."""
    pins = {}
    for r in d16:
        b = r["body"]; key = f'{r["id"]}@{r["revision"]}'; p_ = b.get("plan") if isinstance(b.get("plan"), dict) else {}
        if r["kind"] == "SENSITIVITY" and p_.get("id"):
            pins.setdefault((p_["id"], p_.get("revision")), []).append(key)
        elif r["kind"] == "NOTE" and b.get("schema") == "yuclaw.funding-brief/1" and p_.get("id"):
            pins.setdefault((p_["id"], p_.get("rev")), []).append(key)
        elif r["kind"] == "NOTE" and b.get("schema") == FTERMS_SEMANTICS and p_.get("id"):          # R03-49 wd: saved financing terms
            pins.setdefault((p_["id"], p_.get("rev")), []).append(key)
    for p in plans:
        fr_ = ((p["body"].get("derived_from") or {}).get("from_record")) or {}
        if fr_.get("id") and fr_.get("revision") is not None:
            pins.setdefault((fr_["id"], fr_["revision"]), []).append(f'{p["id"]}@{p["revision"]}')
    return pins


def _ctx_refs(body: dict) -> list:
    from v9.delta import fplan as FP
    out = []
    for x in FP._context_items(body):
        c = x.get("context_ref") if isinstance(x, dict) else None
        if isinstance(c, dict) and c.get("id") and c.get("rev") is not None and (c["id"], c["rev"]) not in [(o["id"], o["rev"]) for o in out]:
            out.append({"id": c["id"], "rev": c["rev"]})
    return out


def _is_step_domain(body: dict) -> bool:
    return ((body.get("derived_from") or {}).get("domain") or {}).get("kind") == "STEP"


def _is_list_domain(body: dict) -> bool:
    return ((body.get("derived_from") or {}).get("domain") or {}).get("kind") == "LIST"


def history(desk, pid: str, plans: list, d16: list, cits: list) -> tuple:
    """R03-28 W01 b: the exact stored bytes of every earlier plan version a carried record is pinned to, never rebuilt from the latest
    version, plus the association revisions those versions cite (transitive source pins) when the package does not already carry them.
    A pin the producer cannot resolve is listed with its reason instead of being fabricated. Returns (revisions, contexts, missing)."""
    from v9.delta import fplan as FP
    st = R.ResearchStore(desk.root); cur = {(p["id"], p["revision"]) for p in plans}; hist, missing = [], []
    for (i, rv), by in sorted(_pins(d16, plans).items(), key=lambda kv: (str(kv[0][0]), str(kv[0][1]))):
        if (i, rv) in cur:
            continue
        try:
            r = st.get(i, int(rv))
        except (DeltaRefusal, ValueError, TypeError):
            missing.append({"plan": f"{i}@{rv}", "pinned_by": sorted(by), "reason": "NOT_IN_PRODUCER_STORE"}); continue
        if r["kind"] != "FUNDING_PLAN" or (r["body"] or {}).get("project") != pid:
            missing.append({"plan": f"{i}@{rv}", "pinned_by": sorted(by), "reason": "NOT_A_PLAN_OF_THIS_PROJECT"}); continue
        body = {k: v for k, v in r["body"].items() if k != "project"}; res = FP.run(body)
        hist.append({"kind": "FUNDING_PLAN", "id": r["id"], "revision": r["revision"], "name": r["name"], "body": body, "plan_sha256": _sha(_j(body)), "plan_digest": FP.digest(body),
                     "pinned_by": sorted(by), "latest_revision_at_export": st.history(i)[-1]["revision"],
                     "expected": {"result_digest": res["result_digest"], "projection_digest": FP.projection(body, res)["projection_digest"], "state": res["state"], "claim": res["claim"]["state"], "obligation_states": res.get("obligation_states")}})
    have = {(c["id"], c["revision"]) for c in cits}; hctx = []
    for h in hist:
        for ref in _ctx_refs(h["body"]):
            if (ref["id"], ref["rev"]) in have:
                continue
            try:
                a = st.get(ref["id"], int(ref["rev"])); b = st.get(a["body"]["binding"]["id"], a["body"]["binding"]["rev"])
            except (DeltaRefusal, KeyError, ValueError, TypeError):
                missing.append({"context": f'{ref["id"]}@{ref["rev"]}', "pinned_by": [f'{h["id"]}@{h["revision"]}'], "reason": "NOT_IN_PRODUCER_STORE"}); continue
            hctx.append({"kind": a["kind"], "id": a["id"], "revision": a["revision"], "name": a["name"], "body": {k: v for k, v in a["body"].items() if k != "project"},
                         "binding_record": {"kind": b["kind"], "id": b["id"], "revision": b["revision"], "body": {k: v for k, v in b["body"].items() if k != "project"}},
                         "pinned_by": [f'{h["id"]}@{h["revision"]}'], "author_state": "NOT_RECORDED (an earlier association revision; recheck on supplied bytes)"})
            have.add((a["id"], a["revision"]))
    return hist, hctx, missing


def export3(desk, rec: dict, ck: dict | None = None, *, citations: list | None = None, exclude=None) -> bytes:
    """Schema /3 when the project has funding plans, citation associations or a fork lineage; otherwise the unchanged /2 (or /1) package.
    `citations` limits the associations to the given ids (default: those saved with this project).
    R03-40 wc: `exclude` (ID@REV strings, the sender's explicit selection) makes a PARTIAL /3 package that leaves out exactly the records that
    block a complete one (blockers()) and lists them in the manifest; without it a blocked project is refused by name (PACKAGE_BLOCKED)."""
    from v9.delta import citectx as CX, fplan as FP, rtypes as RT
    excl_keys = parse_exclusions(exclude) if exclude else []
    exclusions = check_exclusions(blockers(desk, rec, ck), excl_keys) if excl_keys else []
    ex_set = frozenset(excl_keys)
    plans = _plan_records(desk, rec["id"]); cits = _citation_records(desk, rec["id"]) if citations is None else [c for c in _all_citations(desk) if c["id"] in citations]
    ff = rec["body"].get("forked_from")
    from v9.delta import prep as PRP
    prep = PRP.record(desk.root)                                             # R03-23: a research-preparation project always uses /3 (the status travels)
    if not excl_keys:
        bl = blockers(desk, rec, ck)
        if bl:
            raise _blocked(bl)
    st_ = R.ResearchStore(desk.root)
    cal2 = any(m.get("kind") == "SCHEDULE" and (m["id"], m.get("rev") or _latest_rev(st_, m["id"])) not in ex_set and st_.get(m["id"], m.get("rev"))["body"].get("schema") in (PC.SCHEMA_EXACT, PC.SCHEMA_QUOTED, PC.SCHEMA_OPENING_FX) for m in (ck or rec)["body"]["members"])
    from v9.delta import content_review as CRV
    quoted = _undeclared_quotation(_collect(desk, (ck or rec)["body"]["members"], ck, ex_set))         # R03-41 wa: /3 declares it (older readers refuse)
    if not exclusions and not plans and not cits and not (ff and ff.get("txn")) and not prep and not cal2 and not quoted and not CRV.items(desk, rec["id"]):       # R03-34: an exact calendar always travels in /3 (declared contract)
        return export2(desk, rec, ck)
    _registry_ok(plans + cits + [c["binding_record"] for c in cits])
    base2 = open_package2(export2(desk, rec, ck, _from3=True, _exclude=ex_set))
    _m2, p2 = base2[0], base2[1]
    if base2[2] == SCHEMA:                                                 # no financing records: /1 components only; /3 still carries empty /2 parts
        p2 = dict(p2); p2["financing.json"] = {"schema": COMPONENTS2["financing.json"], "records": [], "engine": "yuclaw.financing/1"}; p2["context.json"] = {"schema": COMPONENTS2["context.json"], "requirements": [], "rule": "the recipient's verifier reruns the current checker on supplied bytes; the exported_result label is not trusted"}
    plan_exp = {}; source_rows = []
    checked_at = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    for r in plans:
        res = FP.run(r["body"]); plan_exp[f'{r["id"]}@{r["revision"]}'] = {"result_digest": res["result_digest"], "projection_digest": FP.projection(r["body"], res)["projection_digest"], "state": res["state"], "claim": res["claim"]["state"], "obligation_states": res.get("obligation_states")}
        contexts = CX.plan_context_states(desk, r["body"])
        current = FP.run(r["body"], context_states=contexts)
        source_rows.append({"plan": f'{r["id"]}@{r["revision"]}', "plan_sha256": _sha(_j(r["body"])),
                            "contexts": contexts, "claim": current["claim"]["state"],
                            "reasons": current["claim"].get("reasons", [])})
    source_status = {"schema": SOURCE_STATUS_SEMANTICS, "checked_at": checked_at, "rows": source_rows,
                     "scope": "Exporter observation at this time only; not recipient verification or owner acceptance. Plans without citations do not establish source support."}
    cit_rows = [{"id": f'{c["id"]}@{c["revision"]}', "record": {k: c[k] for k in ("kind", "id", "revision", "name", "body")}, "binding_record": c["binding_record"], "author_state": c["author_state"], "author_state_is": "AUTHOR_ASSERTED (not checked by a recipient until the exact bytes are supplied)"} for c in cits]
    lineage = {"schema": COMPONENTS3["lineage.json"], "project": {"id": rec["id"], "revision": rec["revision"]}, "forked_from": ({k: v for k, v in ff.items() if k in ("project", "checkpoint", "checkpoint_rev", "txn", "fork_state", "id_map")} if ff else None),
               "checkpoint_pins": (ck or {}).get("body", {}).get("closure_pins") if ck else None, "registry": RT.table()}
    parts = {k: _j(v) for k, v in p2.items()}
    sems = sorted({FP.sem(r["body"]) for r in plans})
    include_source_status = FP.SEMANTICS in sems or FP.SEMANTICS_V3 in sems or FP.SEMANTICS_V4 in sems or FP.SEMANTICS_V4S in sems or bool(cits)
    d16 = _drafts16(desk, rec["id"]); excl = excluded_incomplete(desk, rec["id"])
    hist, hctx, hmiss = history(desk, rec["id"], plans, d16, cits)              # R03-28 W01: earlier versions the carried records are pinned to
    if hist or hctx:
        _registry_ok(hist + hctx + [c["binding_record"] for c in hctx])
    hpart = {"historical_revisions": hist, "historical_contexts": hctx, "historical_missing": hmiss,
             "historical_rule": "earlier plan versions are carried only because a carried saved run, brief or derived draft is pinned to them; the current plans are the records above; a recipient replays each from its own bytes and never substitutes another version"} if (hist or hctx or hmiss) else {}
    list_dom = any(_is_list_domain(r["body"]) for r in plans) or any(_is_list_domain(h["body"]) for h in hist)
    parts["plans.json"] = _j({"schema": COMPONENTS3["plans.json"], "records": plans, "expected": plan_exp, "semantics": sems[0] if len(sems) == 1 else sems, **({"source_status_at_export": source_status} if include_source_status else {}), **hpart})
    parts["citations.json"] = _j({"schema": COMPONENTS3["citations.json"], "associations": cit_rows, "rule": "an author's association result is shown as asserted; a recipient rechecks the exact cell on supplied bytes with its own checker"})
    parts["lineage.json"] = _j(lineage)
    if d16 or excl:                                                           # R03-16: new draft records travel in their own declared component
        parts[DRAFTS16] = _j({"schema": DRAFTS16_SCHEMA, "records": d16, "rule": "author labels are assertions; a recipient recomputes views, diffs and sensitivity rows from the records themselves; raw workbook bytes and export trust anchors never travel",
                              **({"excluded_incomplete_revisions": excl} if excl else {})})
    sems16 = sorted({x for r in d16 for x in ((["yuclaw.source-revision-semantics/2"] if r["kind"] == "SOURCE_REVISION" and r["body"].get("semantics") == "yuclaw.source-revision-semantics/2" else []) + ([r["body"].get("schema")] if r["kind"] == "NOTE" else []))})
    for k in ("plans.json", "citations.json", "lineage.json") + ((DRAFTS16,) if d16 else ()):
        o = json.loads(parts[k]); bad = R.authority_fields(o); paths = _sanitize_paths(o)
        if bad or paths:
            raise DeltaRefusal("PACKAGE_AUTHORITY" if bad else "PACKAGE_PATH", f"{k}: refused {bad[:3] or paths[:3]}")
    manifest = {"schema": SCHEMA3, "project": {"id": rec["id"], "revision": rec["revision"]}, "checkpoint": (ck or {}).get("id"), "components": {k: {"schema": (COMPONENTS3.get(k) or DRAFTS16_SCHEMA), "sha256": _sha(v)} for k, v in parts.items()},
                "reference_only": True, "required_semantics": list(REQUIRED_SEMANTICS) + ([SOURCE_STATUS_SEMANTICS] if include_source_status else []) + (["yuclaw.fplan-semantics/2"] if FP.SEMANTICS in sems else []) + ([FP.SEMANTICS_V3] if FP.SEMANTICS_V3 in sems else []) + ([FP.SEMANTICS_V4] if FP.SEMANTICS_V4 in sems else []) + ([FP.SEMANTICS_V4S] if FP.SEMANTICS_V4S in sems else []) + (["yuclaw.project-package-drafts/16"] if (d16 or excl) else []) + sems16, "registry": RT.REGISTRY_VERSION if (d16 or excl or FP.SEMANTICS in sems or FP.SEMANTICS_V3 in sems or FP.SEMANTICS_V4 in sems or FP.SEMANTICS_V4S in sems) else "yuclaw.record-type-registry/1", "note": "reference-only draft research; no approvals, no source bytes; " + AUTHENTICITY}
    cal_exact = sorted({r_["body"].get("schema") for r_ in ((p2.get("records.json") or {}).get("records") or []) if r_.get("kind") == "SCHEDULE"} & {"yuclaw.payment-calendar/2", "yuclaw.payment-calendar/3", "yuclaw.payment-calendar/4"})     # /3: R03-40 wc, declared so older readers refuse
    if _undeclared_quotation((p2.get("records.json") or {}).get("records") or []) and QUOTATION_SEMANTICS not in cal_exact:
        cal_exact = sorted(set(cal_exact) | {QUOTATION_SEMANTICS})              # R03-41 wa: a carried /1 or /2 with an undeclared 'from_per_to' rate
    if cal_exact:                                                                 # R03-34 W03: the exact calendar contract is declared
        manifest["required_semantics"] = list(manifest["required_semantics"]) + cal_exact
    if prep:
        manifest["research_preparation"] = prep; manifest["required_semantics"] = list(manifest["required_semantics"]) + [PREPARATION_SEMANTICS]
    if hpart:
        manifest["required_semantics"] = list(manifest["required_semantics"]) + [HISTORY_SEMANTICS]
    if list_dom:
        manifest["required_semantics"] = list(manifest["required_semantics"]) + [LIST_SEMANTICS]
    if any(_is_step_domain(r_["body"]) for r_ in json.loads(parts["plans.json"])["records"] + (json.loads(parts["plans.json"]).get("historical_revisions") or [])):
        manifest["required_semantics"] = list(manifest["required_semantics"]) + [STEP_SEMANTICS]
    if any(r_["body"].get("undated_bounds") for r_ in json.loads(parts["plans.json"])["records"] + (json.loads(parts["plans.json"]).get("historical_revisions") or [])):
        manifest["required_semantics"] = list(manifest["required_semantics"]) + [UNDATED_SEMANTICS]   # R03-49 wx: older readers refuse saved undated bounds
    if exclusions:                                                                # R03-40 wc: a partial package says so, and older readers refuse it
        manifest["completeness"] = "PARTIAL"; manifest["exclusions"] = exclusions
        manifest["required_semantics"] = list(manifest["required_semantics"]) + [EXCLUSIONS_SEMANTICS]
    bio = io.BytesIO()
    with zipfile.ZipFile(bio, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in [("MANIFEST.json", _j(manifest))] + sorted(parts.items()):
            zi = zipfile.ZipInfo(name, date_time=ZDT); zi.compress_type = zipfile.ZIP_DEFLATED; z.writestr(zi, data)
    return bio.getvalue()


def _drafts16(desk, pid) -> list:
    from v9.delta import fbrief as FB
    st = R.ResearchStore(desk.root); out = []
    for k in DRAFT16_KINDS + ("NOTE",):
        for r in st.current(k):                                              # current(): staged children of an incomplete revision never travel
            if k == "NOTE" and r["body"].get("schema") not in (FB.SCHEMA, ETF_RETURN_CMP_SEMANTICS, DATED_EVIDENCE_SEMANTICS, CONTENT_SEMANTICS[0], FTERMS_SEMANTICS):   # R03-16B-FIX plan briefs, R03-26 ETF return comparisons; other notes keep their R03-13 route
                continue
            if (r["body"] or {}).get("project") == pid:
                b = {kk: vv for kk, vv in r["body"].items() if kk not in ("project", "revision_txn")}
                out.append({"kind": r["kind"], "id": r["id"], "revision": r["revision"], "name": r["name"], "body": b})
    from v9.delta import content_review as CRV
    out += CRV.package_records(desk, pid)                                     # R03-37 W03: decision receipts travel as history
    _registry_ok(out)
    return out


def excluded_incomplete(desk, pid) -> list:
    """R03-16B-FIX F15.10: staged children of a revision transaction that never committed (PREPARED or QUARANTINED) are excluded from forks
    and packages; the exclusion is stated explicitly instead of silently."""
    st = R.ResearchStore(desk.root); state = {}
    for r in st.records("REVISION_TXN"):
        state[r["body"]["txn"]] = r["body"]["state"]
    out = {}
    for r in st.staged():
        if (r["body"] or {}).get("project") == pid:
            t = r["body"]["revision_txn"]; out.setdefault(t, {"txn": t, "state": state.get(t, "PREPARED"), "records": []})["records"].append({"kind": r["kind"], "id": r["id"], "revision": r["revision"]})
    return [dict(v, status="EXCLUDED: an incomplete revision transaction; its staged drafts are invisible and never travel") for _, v in sorted(out.items())]


def _all_citations(desk):
    st = R.ResearchStore(desk.root); out = []
    from v9.delta import citectx as CX
    for r in st.current("CITATION_CONTEXT"):
        b = st.get(r["body"]["binding"]["id"], r["body"]["binding"]["rev"])
        out.append({"kind": r["kind"], "id": r["id"], "revision": r["revision"], "name": r["name"], "body": {k: v for k, v in r["body"].items() if k != "project"},
                    "binding_record": {"kind": b["kind"], "id": b["id"], "revision": b["revision"], "body": {k: v for k, v in b["body"].items() if k != "project"}}, "author_state": CX.check(desk, r)["state"]})
    return out


def _member_checks(z) -> None:
    """Refuse before reading any member: traversal, absolute or drive paths, backslashes, symlink entries, case-insensitive or
    Unicode-normalized name collisions, and any member that is not a declared component."""
    import stat
    import unicodedata
    infos = z.infolist(); names = [i.filename for i in infos]
    for i in infos:
        n = i.filename
        if n.startswith("/") or ".." in n.split("/") or "\\" in n or (len(n) > 1 and n[1] == ":") or any(ord(ch) < 32 for ch in n):
            raise DeltaRefusal("PACKAGE_INVALID", f"unsafe member path {n!r}; nothing was read")
        if stat.S_ISLNK((i.external_attr >> 16) & 0o177777):
            raise DeltaRefusal("PACKAGE_INVALID", f"symlink member {n!r} refused; nothing was read")
    folded = [unicodedata.normalize("NFKC", n).casefold() for n in names]
    if len(set(folded)) != len(folded):
        raise DeltaRefusal("PACKAGE_INVALID", "two members differ only by letter case or Unicode normalization; nothing was read")
    extra = sorted(set(names) - {"MANIFEST.json"} - set(COMPONENTS3) - {DRAFTS16})
    if extra:
        raise DeltaRefusal("PACKAGE_INVALID", f"members that are not declared components (never read or run): {extra[:4]}")


def _check_exclusions_declared(m) -> None:
    """R03-40 wc: exclusions, completeness PARTIAL and EXCLUSIONS_SEMANTICS come together or not at all; each exclusion names a record and its reason."""
    declared = EXCLUSIONS_SEMANTICS in (m.get("required_semantics") or [])
    ex = m.get("exclusions"); comp = m.get("completeness")
    if (ex is not None or comp is not None) != declared:
        raise DeltaRefusal("PACKAGE_SCHEMA_UNSUPPORTED", "the package's exclusions and their required semantic disagree; nothing was replayed")
    if not declared:
        return
    ok = comp == "PARTIAL" and isinstance(ex, list) and ex and all(isinstance(x, dict) and set(x) == set(EXCLUSION_FIELDS) and x.get("selected_by") == SELECTED_BY and x.get("state") in EXCLUSION_STATES
                                                                    and isinstance(x.get("id"), str) and isinstance(x.get("revision"), int) for x in ex)
    if not ok:
        raise DeltaRefusal("PACKAGE_SCHEMA_UNSUPPORTED", "the package's list of excluded records is not complete or not in the declared form; nothing was replayed")


def open_package3(data: bytes) -> tuple:
    """Reads /1, /2 and /3. A /3 package with an unknown required semantic, an undeclared record type, an unsafe member or any
    authority-shaped content is refused before anything is processed."""
    if len(data) > MAX_BYTES:
        raise DeltaRefusal("PACKAGE_TOO_LARGE", f"above {MAX_BYTES} bytes")
    try:
        z = _ISO.open_zip(data)
    except zipfile.BadZipFile:
        raise DeltaRefusal("PACKAGE_INVALID", "not a readable package (truncated or not a zip)") from None
    _member_checks(z)
    try:
        m = json.loads(z.read("MANIFEST.json"))
    except (KeyError, ValueError):
        raise DeltaRefusal("PACKAGE_INVALID", "no readable MANIFEST.json") from None
    if m.get("schema") in (SCHEMA, SCHEMA2):
        return open_package2(data)
    if m.get("schema") != SCHEMA3:
        raise DeltaRefusal("PACKAGE_SCHEMA_UNSUPPORTED", f"this reader understands {SCHEMA}, {SCHEMA2} and {SCHEMA3}, not {m.get('schema')!r}; nothing was imported")
    if set(m) - MANIFEST_FIELDS3:
        raise DeltaRefusal("PACKAGE_SCHEMA_UNSUPPORTED", f"unexpected manifest fields: {sorted(set(m) - MANIFEST_FIELDS3)}")
    unknown_sem = sorted(set(m.get("required_semantics") or []) - set(SEMANTICS_IMPLEMENTED))
    if unknown_sem:
        raise DeltaRefusal("PACKAGE_SCHEMA_UNSUPPORTED", f"required semantics this reader does not implement: {unknown_sem}; nothing was imported (no action, restriction or unresolved field is dropped)")
    _check_exclusions_declared(m)                                              # R03-40 wc
    rp = m.get("research_preparation")                                        # R03-23: a declared research-preparation status must be complete and declared
    if (rp is None) != (PREPARATION_SEMANTICS not in (m.get("required_semantics") or [])) or (rp is not None and (not isinstance(rp, dict) or rp.get("state") != "RESEARCH_PREPARATION")):
        raise DeltaRefusal("PACKAGE_SCHEMA_UNSUPPORTED", "the research-preparation status and its required semantic disagree; nothing was replayed")
    if sum(i.file_size for i in z.infolist()) > MAX_UNCOMPRESSED:
        raise DeltaRefusal("PACKAGE_TOO_LARGE", "uncompressed size too large")
    parts = {}; names3 = set(z.namelist())
    for name, schema in COMPONENTS3.items():
        c = (m.get("components") or {}).get(name)
        if not c or name not in names3:                                    # R03-21: declared but absent is a typed refusal, not a KeyError
            raise DeltaRefusal("PACKAGE_COMPONENT_MISSING", f"{name}{'' if c else ' is not declared'}{' is declared in the manifest but absent from the package' if c else ''}; nothing was replayed")
        if c.get("schema") != schema:
            raise DeltaRefusal("PACKAGE_SCHEMA_UNSUPPORTED", f"{name}: {c.get('schema')!r}")
        b = z.read(name)
        if _sha(b) != c["sha256"]:
            raise DeltaRefusal("PACKAGE_COMPONENT_CHANGED", f"{name} does not match its manifest hash")
        parts[name] = json.loads(b)
        if parts[name].get("schema") != schema:
            raise DeltaRefusal("PACKAGE_SCHEMA_UNSUPPORTED", f"{name} declares {parts[name].get('schema')!r}")
    if DRAFTS16 in (m.get("components") or {}):
        c = m["components"][DRAFTS16]
        if c.get("schema") != DRAFTS16_SCHEMA or "yuclaw.project-package-drafts/16" not in (m.get("required_semantics") or []):
            raise DeltaRefusal("PACKAGE_SCHEMA_UNSUPPORTED", f"{DRAFTS16}: undeclared or unsupported component")
        if DRAFTS16 not in names3:
            raise DeltaRefusal("PACKAGE_COMPONENT_MISSING", f"{DRAFTS16} is declared in the manifest but absent from the package; nothing was replayed")
        b = z.read(DRAFTS16)
        if _sha(b) != c["sha256"]:
            raise DeltaRefusal("PACKAGE_COMPONENT_CHANGED", f"{DRAFTS16} does not match its manifest hash")
        parts[DRAFTS16] = json.loads(b)
    elif DRAFTS16 in z.namelist():
        raise DeltaRefusal("PACKAGE_INVALID", f"{DRAFTS16} is present but not declared in the manifest")
    else:                                                                       # R03-43 xe (CH13): the writer declares these only when drafts16.json is carried;
        d16_only = sorted(set(m.get("required_semantics") or []) & set(D16_ONLY_SEMANTICS))   # declared without it, the component (and its entry) was removed
        if d16_only:
            raise DeltaRefusal("PACKAGE_COMPONENT_MISSING", f"the package declares {d16_only}, which only {DRAFTS16} carries, but {DRAFTS16} is not in the package; nothing was replayed")
    carried = {(r_.get("id"), r_.get("revision")) for r_ in (parts.get("records.json") or {}).get("records") or []}
    if any((x["id"], x["revision"]) in carried for x in m.get("exclusions") or []):         # R03-40 wc: an exclusion is never a carried record
        raise DeltaRefusal("PACKAGE_SCHEMA_UNSUPPORTED", "a record the manifest lists as excluded is also carried; nothing was replayed")
    from v9.delta import rtypes as RT
    pj = parts["plans.json"]; req_ = m.get("required_semantics") or []
    if (HISTORY_SEMANTICS in req_) != any(k in pj for k in HISTORY_KEYS):     # R03-28 W01: declared iff carried
        raise DeltaRefusal("PACKAGE_COMPONENT_MISSING", "the earlier-plan-version declaration and plans.json disagree; nothing was replayed")
    hrev, hctx_ = pj.get("historical_revisions") or [], pj.get("historical_contexts") or []
    if not isinstance(hrev, list) or not isinstance(hctx_, list) or not isinstance(pj.get("historical_missing") or [], list) or any(not isinstance(h, dict) or h.get("kind") != "FUNDING_PLAN" or not isinstance(h.get("body"), dict) for h in hrev) or any(not isinstance(h, dict) or not isinstance(h.get("kind"), str) or not isinstance(h.get("body"), dict) for h in hctx_):
        raise DeltaRefusal("PACKAGE_INVALID", "earlier plan versions are malformed; nothing was replayed")
    keys_ = [(r["id"], r["revision"]) for r in pj["records"]] + [(h.get("id"), h.get("revision")) for h in hrev]
    if len(set(keys_)) != len(keys_):
        raise DeltaRefusal("PACKAGE_INVALID", "two package members claim the same plan version; nothing was replayed (a version is never substituted by another member with the same id)")
    if any(_is_list_domain(r["body"]) for r in pj["records"] + hrev) and LIST_SEMANTICS not in req_:
        raise DeltaRefusal("PACKAGE_SCHEMA_UNSUPPORTED", "a listed inverse domain is carried but not declared; nothing was replayed")
    if any(_is_step_domain(r["body"]) for r in pj["records"] + hrev) and STEP_SEMANTICS not in req_:
        raise DeltaRefusal("PACKAGE_SCHEMA_UNSUPPORTED", "an inverse domain with a permitted step is carried but not declared; nothing was replayed")
    recs = [r for r in parts["plans.json"]["records"]] + list(hrev) + list(hctx_) + [h["binding_record"] for h in hctx_ if isinstance(h, dict) and isinstance(h.get("binding_record"), dict)] + list((parts.get(DRAFTS16) or {}).get("records") or []) + [a["record"] for a in parts["citations.json"]["associations"]] + [a["binding_record"] for a in parts["citations.json"]["associations"]] + list(parts["financing.json"]["records"])
    bad_t = sorted({r["kind"] for r in recs if RT.rule(r["kind"]) not in ("COPY",)})
    if bad_t:
        raise DeltaRefusal("PACKAGE_TYPE", f"record types without a portable rule: {bad_t}; nothing was imported")
    snapshot = parts["plans.json"].get("source_status_at_export")
    declared = SOURCE_STATUS_SEMANTICS in (m.get("required_semantics") or [])
    if declared != (snapshot is not None):
        raise DeltaRefusal("PACKAGE_COMPONENT_MISSING", "source status declaration and component disagree")
    if snapshot is not None:
        try:
            if snapshot["schema"] != SOURCE_STATUS_SEMANTICS:
                raise ValueError("unsupported source status schema")
            when = datetime.datetime.fromisoformat(snapshot["checked_at"])
            if when.tzinfo is None:
                raise ValueError("source check time needs a timezone")
            plans = {f'{r["id"]}@{r["revision"]}': _sha(_j(r["body"])) for r in parts["plans.json"]["records"]}
            observed = snapshot["rows"]
            if len(observed) != len(plans) or {r["plan"]: r["plan_sha256"] for r in observed} != plans:
                raise ValueError("source status does not bind each exported plan")
            if any(not isinstance(r["contexts"], list) or not isinstance(r["claim"], str) or not isinstance(r["reasons"], list) for r in observed):
                raise ValueError("invalid source status row")
        except (KeyError, TypeError, ValueError):
            raise DeltaRefusal("PACKAGE_INVALID", "invalid or mismatched source status snapshot") from None
    for name, o in parts.items():
        bad = R.authority_fields(o)
        if bad:
            raise DeltaRefusal("PACKAGE_AUTHORITY", f"{name}: authority-like fields are refused, never imported: {bad[:3]}")
        p = _sanitize_paths(o)
        if p:
            raise DeltaRefusal("PACKAGE_PATH", f"{name}: local absolute paths are refused: {p[:3]}")
    import re as _re
    ABS = _re.compile(r"^(?:/(?:etc|var|usr|root|opt|srv|mnt|media|proc|sys|dev|run|home|Users|tmp|private)(?:/|$)|[A-Za-z]:\\|file:|~/)")
    def abs_paths(o, at="$"):
        if isinstance(o, dict):
            return [x for k, v in o.items() for x in abs_paths(v, f"{at}.{k}")]
        if isinstance(o, list):
            return [x for i, v in enumerate(o) for x in abs_paths(v, f"{at}[{i}]")]
        return [at] if isinstance(o, str) and ABS.match(o) else []
    for name, o in parts.items():
        ap = abs_paths(o)
        if ap:
            raise DeltaRefusal("PACKAGE_PATH", f"{name}: local paths are refused and never read: {ap[:3]}")
    return m, parts, SCHEMA3


def _as_v2(m, parts) -> bytes:
    m2 = {k: v for k, v in m.items() if k not in ("components", "required_semantics", "registry", "research_preparation", "completeness", "exclusions")} | {"schema": SCHEMA2}   # R03-40 wc: exclusions are read by verify3
    ps = {k: _j(parts[k]) for k in COMPONENTS2}
    m2["components"] = {k: {"schema": COMPONENTS2[k], "sha256": _sha(v)} for k, v in ps.items()}
    bio = io.BytesIO()
    with zipfile.ZipFile(bio, "w") as z:
        for name, data in [("MANIFEST.json", _j(m2))] + sorted(ps.items()):
            z.writestr(name, data)
    return bio.getvalue()


def verify3(data: bytes, evidence_dir=None) -> dict:
    """Everything verify2 reports, plus: plan replay (result and canonical projection), and every citation association rechecked
    INDEPENDENTLY on supplied bytes — the author's state is shown as an assertion and never used. Without bytes the association
    stays AUTHOR_ASSERTED / NOT_CHECKED_HERE. Authorship stays UNSIGNED. No network, no execution, nothing imported."""
    from v9.delta import ctxbind as CB, fplan as FP
    try:
        m, parts, schema = open_package3(data)
    except DeltaRefusal as exc:
        return {"schema": "yuclaw.project-package-verification/3", "network": "NOT_USED", "execution": "NONE", "authority_imported": "NONE", "authenticity": AUTHENTICITY,
                "integrity": {"state": "REFUSED", "code": exc.code, "reason": str(exc)}, "arithmetic": {"state": "NOT_RUN"}, "source_bytes": {"state": "NOT_RUN"}, "locators": {"state": "NOT_RUN"}, "typed_context": {"state": "NOT_RUN"}, "plans": {"state": "NOT_RUN"}, "associations": {"state": "NOT_RUN"},
                "four_results": four_results({"integrity": {"state": "REFUSED", "code": exc.code}})}
    if schema != SCHEMA3:
        o2 = verify2(data, evidence_dir) | {"plans": {"state": "NOT_IN_THIS_PACKAGE_FORMAT"}, "associations": {"state": "NOT_IN_THIS_PACKAGE_FORMAT"}, "source_status_at_export": {"state": "NOT_RECORDED"}}
        return o2 | {"four_results": four_results(o2)}
    ex_rows = m.get("exclusions") or []
    out = verify2(_as_v2(m, parts), evidence_dir, excluded=[(x["id"], x["revision"]) for x in ex_rows]); out["schema"] = "yuclaw.project-package-verification/3"; out["package_schema"] = SCHEMA3; out["read_rule"] = READ_RULES[SCHEMA3]
    if ex_rows:                                                                 # R03-40 wc: the same limitation the sender saw
        out["completeness"] = {"state": "PARTIAL", "excluded": [dict(x) for x in ex_rows], "arithmetic_scope": "CARRIED_RECORDS_ONLY",
                               "rule": "the sender chose to leave these records out because they could not be packaged; they are not in this package, nothing was calculated from them here, and the arithmetic result covers the carried records only"}
    rows = []
    for r in parts["plans.json"]["records"]:
        key = f'{r["id"]}@{r["revision"]}'; exp = parts["plans.json"]["expected"].get(key) or {}
        sk = scale_check(r["body"])
        if (sk.get("workbook_scale_contract") or {}).get("state") == "MISMATCH":
            rows.append({"plan": key, "state": "REFUSED", "code": "WB_SCALE_CONTRACT_MISMATCH", **sk}); continue
        try:
            res = FP.run(r["body"]); pj = FP.projection(r["body"], res)["projection_digest"]
            rows.append({"plan": key, **sk, "semantics": res["semantics"], "known_limits": res.get("known_limits"), "obligation_states": res.get("obligation_states"),
                         "state": "REPRODUCED" if (res["result_digest"], pj) == (exp.get("result_digest"), exp.get("projection_digest")) else "NOT_REPRODUCED", "claim": res["claim"]["state"], "claim_reasons": res["claim"].get("reasons"), "limits": res["claim"].get("limits"),
                         "actions": len(r["body"].get("actions") or []), "restricted_lots": sorted({k for s_ in res.get("scenarios") or [] for k in s_["outcomes"]["end_by_lot"]}), "unresolved": [b["code"] for b in res.get("blocked") or []] + [k["reason"] for k in res.get("kept_out") or []]})
            if r["body"].get("fx"):                                             # R03-49 wx: the replayed rates; a withheld plan states no first unpaid amount
                from v9.delta import fxsurface as _FXS
                fxc = _FXS.context(r["body"], res); rows[-1]["fx"] = fxc; rows[-1]["first_unpaid"] = None if _FXS.withheld(fxc) else first_unpaid(res)
        except DeltaRefusal as exc:
            rows.append({"plan": key, "state": "REFUSED", "code": exc.code})
    hist = {"ok": {}, "bad": {}, "missing": {}}                                 # R03-28 W01: earlier versions replayed from their own carried bytes
    for h in parts["plans.json"].get("historical_revisions") or []:
        key = f'{h.get("id")}@{h.get("revision")}'; exp = h.get("expected") or {}
        if _sha(_j(h["body"])) != h.get("plan_sha256"):
            hist["bad"][(h.get("id"), h.get("revision"))] = "the carried bytes of this version do not match its recorded hash"
            rows.append({"plan": key, "version": "HISTORICAL", "state": "REFUSED", "code": "PLAN_VERSION_HASH_MISMATCH", "pinned_by": h.get("pinned_by")}); continue
        try:
            res = FP.run(h["body"]); pj_ = FP.projection(h["body"], res)["projection_digest"]
            hist["ok"][(h["id"], h["revision"])] = h["body"]
            rows.append({"plan": key, "version": "HISTORICAL", **scale_check(h["body"]), "pinned_by": h.get("pinned_by"), "latest_revision_at_export": h.get("latest_revision_at_export"), "semantics": res["semantics"], "obligation_states": res.get("obligation_states"),
                         "state": "REPRODUCED" if (res["result_digest"], pj_) == (exp.get("result_digest"), exp.get("projection_digest")) else "NOT_REPRODUCED", "claim": res["claim"]["state"], "claim_reasons": res["claim"].get("reasons"),
                         "actions": len(h["body"].get("actions") or []), "first_unpaid": first_unpaid(res)})
        except DeltaRefusal as exc:
            rows.append({"plan": key, "version": "HISTORICAL", "state": "REFUSED", "code": exc.code, "pinned_by": h.get("pinned_by")})
    for mi in parts["plans.json"].get("historical_missing") or []:
        if isinstance(mi, dict) and mi.get("plan"):
            i_, _, r_ = str(mi["plan"]).rpartition("@")
            hist["missing"][(i_, int(r_) if r_.isdigit() else r_)] = mi.get("reason") or "NOT_CARRIED"
    for r in rows:
        r.setdefault("version", "CURRENT")
    snapshot = parts["plans.json"].get("source_status_at_export")
    out["source_status_at_export"] = ({"state": "EXPORTER_ASSERTION", "trusted_for_recipient_support": False,
                                     "recipient_current_support": "NOT_CHECKED_HERE", "observation": snapshot}
                                    if snapshot else {"state": "NOT_RECORDED", "recipient_current_support": "NOT_CHECKED_HERE"})
    out["plans"] = {"state": "NONE" if not rows else ("REPRODUCED" if all(x["state"] == "REPRODUCED" for x in rows) else "NOT_REPRODUCED"), "rows": rows, "semantics": parts["plans.json"].get("semantics")}
    files = PS.scan_dir(evidence_dir)["files"] if evidence_dir else {}
    arows = []
    for a in parts["citations.json"]["associations"]:
        b = a["record"]["body"]; sha = b["locator"]["doc_sha256"]; row = {"id": a["id"], "fact_id": b["citation"].get("fact_id"), "author_state": a["author_state"], "author_state_trusted": False}
        f = files.get(sha)
        if f is None:
            arows.append(row | {"recipient_state": "NOT_CHECKED_HERE", "bytes": "SOURCE_MISSING", "shown_as": "AUTHOR_ASSERTED"}); continue
        try:
            prop = CB.propose(f["raw"], b["locator"]["table"], b["locator"]["row"], b["locator"]["col"])
        except DeltaRefusal as exc:
            arows.append(row | {"recipient_state": "LOCATOR_MISSING", "bytes": "AVAILABLE", "why": str(exc)}); continue
        loc_ok = prop["locator"].get("row_label") == b["locator"].get("row_label") and prop["locator"].get("headers") == b["locator"].get("headers")
        emap = {k: v["name"] for k, v in (b.get("entity_mapping") or {}).items()}
        from v9.delta import citectx as CX
        own_map = CX.dei_mapping(f["raw"])
        map_ok = all(own_map.get(k, {}).get("name") == v for k, v in emap.items())
        again = CB.draft(prop, entity_map=emap if map_ok else {})
        chk = CB.check(again, b["request"], f["raw"], cite_value=b["citation"].get("value"), cite_unit=b["citation"].get("unit"), quote=b["citation"].get("quote"))
        arows.append(row | {"recipient_state": chk["state"], "bytes": "AVAILABLE", "locator": "LOCATED" if loc_ok else "LOCATOR_MISMATCH", "entity_mapping_rechecked": "MATCHES_DOCUMENT" if map_ok else "NOT_STATED_BY_DOCUMENT (mapping not used)",
                            "fields": {k: v.get("state") for k, v in chk["fields"].items()}, "conflicts": chk["conflicts"], "agrees_with_author": chk["state"] == a["author_state"]})
    st_ = {x["recipient_state"] for x in arows}
    out["associations"] = {"state": "NONE" if not arows else ("NOT_CHECKED_HERE" if st_ == {"NOT_CHECKED_HERE"} else ("CONFLICT" if "CONFLICT" in st_ else ("SUPPORTED" if st_ == {"SUPPORTED"} else "PARTLY_CHECKED"))), "rows": arows,
                           "rule": "an author's state is an assertion; only a recheck on the exact supplied bytes gives a recipient result"}
    out["lineage"] = {k: parts["lineage.json"].get(k) for k in ("project", "forked_from", "checkpoint_pins")}
    out["required_semantics"] = m.get("required_semantics")
    out["research_preparation"] = m.get("research_preparation")
    out["drafts16"] = verify_drafts16(parts.get(DRAFTS16), parts["plans.json"]["records"], files, history=hist, citations=(parts.get("citations.json") or {}).get("associations")) if parts.get(DRAFTS16) else {"state": "NONE"}
    out["historical"] = {"carried": len(hist["ok"]) + len(hist["bad"]), "replayable": len(hist["ok"]), "hash_mismatch": [f"{k[0]}@{k[1]}" for k in hist["bad"]], "missing": [f"{k[0]}@{k[1]}" for k in hist["missing"]],
                         "rule": "an earlier version is replayed only from its own carried bytes; a missing or mismatched version is never replaced by the current plan"}
    out["derived_searches"] = derived_searches(parts["plans.json"]["records"], hist["ok"])
    out["four_results"] = four_results(out)
    return out


_ARITH_OK = ("REPRODUCED", "NONE", "NOT_IN_THIS_PACKAGE_FORMAT")


def four_results(v: dict) -> dict:
    """R03-43 xe (order §09): integrity, arithmetic agreement, chronology and semantic interpretation as FOUR separate results of one
    recipient check, each with what it does NOT establish. Derived only from the verification itself; nothing is recomputed or trusted here."""
    if v["integrity"]["state"] == "REFUSED":
        nr = {"state": "NOT_RUN", "why": "the package was refused before anything was read"}
        return {"integrity": {"state": "REFUSED", "code": v["integrity"].get("code")}, "arithmetic": nr, "chronology": nr, "semantic": nr}
    comp = (v.get("completeness") or {}).get("state")
    integ = {"state": "SELF_CONSISTENT", "completeness": comp or "AS_DECLARED", "authenticity": "UNSIGNED",
             "not_established": "who made the package, and whether anything was left out that the manifest does not declare"}
    parts_ = {"project_records": (v.get("arithmetic") or {}).get("state"), "funding_plans": (v.get("plans") or {}).get("state"), "saved_runs_and_drafts": (v.get("drafts16") or {}).get("state"), "bounded_searches": (v.get("derived_searches") or {}).get("state")}
    sts = {k: x for k, x in parts_.items() if x is not None}
    if any(x in ("NOT_REPRODUCED", "REFUSED") for x in sts.values()):
        a = "NOT_REPRODUCED"
    elif any(x not in _ARITH_OK + ("RECOMPUTED_UNDER_LATER_RULE",) for x in sts.values()):
        a = "PARTLY_REPRODUCIBLE"
    elif "RECOMPUTED_UNDER_LATER_RULE" in sts.values():
        a = "RECOMPUTED_UNDER_LATER_RULE"
    else:
        a = "REPRODUCED"
    arith = {"state": a, "parts": sts, "scope": "CARRIED_RECORDS_ONLY" if comp == "PARTIAL" else "ALL_CARRIED_RECORDS",
             "not_established": "that the inputs are true, complete or current; agreement only shows the stored results follow from the stored inputs"}
    ao = v.get("as_of") or {}; snap = (v.get("source_status_at_export") or {}).get("observation") or {}
    chrono = {"state": "AS_OF_CHECKPOINT" if ao.get("checkpoint") else "AS_OF_EXPORT", "checkpoint": ao.get("checkpoint"), "cutoff": ao.get("cutoff"),
              "sender_source_check_at": snap.get("checked_at"), "sender_source_check_is": "EXPORTER_ASSERTION" if snap else "NOT_RECORDED",
              "earlier_versions_carried": (v.get("historical") or {}).get("carried", 0), "current": False,
              "not_established": "that these results are current: nothing was checked against sources or records later than the package"}
    ctx = (v.get("typed_context") or {}).get("state"); asc = (v.get("associations") or {}).get("state"); later = a == "RECOMPUTED_UNDER_LATER_RULE" or any(x == "RECOMPUTED_UNDER_LATER_RULE" for x in sts.values())
    checked = [x for x in (ctx, asc) if x not in (None, "NONE", "NOT_IN_THIS_PACKAGE_FORMAT", "NO_CONTEXT_REQUIREMENTS")]
    if any(x == "CONFLICT" for x in checked):
        sem = "SOURCE_READING_CONFLICT"
    elif later:
        sem = "LATER_RULE_DIFFERS"
    elif not checked:
        sem = "NO_SOURCE_READINGS_TO_CHECK"
    elif all(x in ("MATCHED", "SUPPORTED") for x in checked):
        sem = "READINGS_CHECKED_HERE"
    else:
        sem = "READINGS_NOT_CHECKED_HERE"
    semantic = {"state": sem, "rules": v.get("required_semantics") or [v.get("package_schema")], "rules_implemented": True, "typed_context": ctx, "citation_contexts": asc,
                "undeclared_quotations": len(v.get("quotation_not_declared") or []),
                "not_established": "that each source means what the record reads it as, except where the exact source bytes were supplied and rechecked here; nothing here is an owner review"}
    return {"integrity": integ, "arithmetic": arith, "chronology": chrono, "semantic": semantic}


WB_TEMPLATES = ("yuclaw.funding-plan-workbook/1", "yuclaw.funding-plan-workbook/2")


def scale_check(body: dict) -> dict:
    """R03-31 W01: the plan's money unit as carried, and, for a draft saved from a template-2 workbook return, whether the carried
    scale contract agrees with it. The recipient never converts: a disagreement or an unknown template refuses the row."""
    from v9.delta import fplan as FP
    out = {"money_unit": body.get("money_unit")}
    sc = (body.get("derived_from") or {}).get("scale_contract") if (body.get("derived_from") or {}).get("workbook_return") else None
    if sc is None:
        return out
    try:
        ccy, scale = FP.money_unit(body.get("money_unit"))
    except DeltaRefusal:
        ccy, scale = None, None
    ok = isinstance(sc, dict) and sc.get("template") in WB_TEMPLATES and sc.get("money_unit") == body.get("money_unit") and sc.get("currency") == ccy and sc.get("scale") == scale and sc.get("conversion") == "NONE"
    out["workbook_scale_contract"] = {"state": "CONSISTENT" if ok else "MISMATCH", "template": sc.get("template") if isinstance(sc, dict) else None, "money_unit": sc.get("money_unit") if isinstance(sc, dict) else None,
                                      "rule": "the amounts are the plan's own numbers in this unit; the recipient converts nothing"}
    return out


def first_unpaid(res: dict):
    """The first listed obligation not paid when due in the first tested scenario (date order), or None when every one is paid."""
    s0 = res["scenarios"][0]["outcomes"] if res.get("scenarios") else {}
    obs = sorted(s0.get("obligations") or [], key=lambda o: (o.get("date") or "", o["id"]))
    f = next((o for o in obs if o.get("state") != "PAID" and o.get("unpaid") not in (None, "0")), None)
    return f and {k: f.get(k) for k in ("id", "date", "due", "paid", "unpaid", "state")}


def derived_searches(records: list, hist_ok: dict) -> dict:
    """R03-28 W02 d: a carried bounded-inverse draft's search is rerun here on the exact source plan version it came from (current or a
    carried earlier version), with its own domain (range or list) and cap, and compared with the selected value and evaluated scope."""
    from v9.delta import finverse as FI
    by = {(r["id"], r["revision"]): r["body"] for r in records} | dict(hist_ok); rows = []
    for r in records:
        d = r["body"].get("derived_from") or {}
        if not d.get("inverse"):
            continue
        src = d.get("from_record") or {}; dom = d.get("domain") or {}; key = f'{r["id"]}@{r["revision"]}'
        row = {"record": key, "from": f'{src.get("id")}@{src.get("revision")}', "domain": dom, "cap": d.get("cap"), "selected": d.get("threshold"), "evaluated_recorded": d.get("evaluated")}
        sb = by.get((src.get("id"), src.get("revision")))
        if sb is None:
            rows.append(row | {"state": "NOT_REPRODUCIBLE_SOURCE_PLAN_MISSING", "why": "the plan version the search ran on is not in this package"}); continue
        try:
            tgt = None if d.get("target") in (None, "ALL_LISTED") else d["target"]
            if dom.get("kind") == "LIST":
                res = FI.inverse(sb, d["variable"]["id"], "", "", d.get("cap"), target=tgt, values=[str(v) for v in dom.get("submitted") or dom.get("values") or []])
            else:
                res = FI.inverse(sb, d["variable"]["id"], dom.get("lower"), dom.get("upper"), d.get("cap"), target=tgt, step=dom.get("step"))
            same = res.get("outcome") == "THRESHOLD_FOUND" and res.get("threshold") == str(d.get("threshold")) and (res.get("evaluated") == d.get("evaluated") if dom.get("kind") == "LIST" else True)
            rows.append(row | {"state": "REPRODUCED" if same else "NOT_REPRODUCED", "outcome": res.get("outcome"), "threshold": res.get("threshold"), "evaluated": res.get("evaluated") or [t_["value"] for t_ in res.get("tested") or []],
                               "not_evaluated": res.get("untested"), "statement": res.get("statement")})
        except (DeltaRefusal, KeyError, TypeError, ValueError) as exc:
            rows.append(row | {"state": "REFUSED", "code": getattr(exc, "code", type(exc).__name__)})
    return {"state": "NONE" if not rows else ("REPRODUCED" if all(x["state"] == "REPRODUCED" for x in rows) else "PARTLY_REPRODUCED"), "rows": rows,
            "rule": "the search is rerun here with the same forward engine on the carried source version; nothing is claimed for unlisted or untested values"}


def _d16_sources(r, holdings, files):
    """R03-26: the source documents a drafts16 row depends on, and whether the recipient supplied their exact bytes (by hash)."""
    b = r["body"]; shas = []
    if r["kind"] == "ETF_HOLDINGS":
        shas = [(b.get("source") or {}).get("doc_sha256")]
    elif r["kind"] == "COMPANY_LINK":
        shas = [((holdings.get(b.get("fund")) or {}).get("source") or {}).get("doc_sha256"), (((b.get("condition") or {}).get("statement")) or {}).get("doc_sha256")]
    elif r["kind"] == "NOTE" and b.get("schema") == ETF_RETURN_CMP_SEMANTICS:
        shas = [((b.get(k) or {}).get("source") or {}).get("doc_sha256") for k in ("a", "b")]
    elif r["kind"] == "NOTE" and b.get("schema") == DATED_EVIDENCE_SEMANTICS:
        shas = sorted({s_["source"]["doc_sha256"] for s_ in b["statements"]})
    return [{"sha256": s_, "bytes": "SUPPLIED" if s_ in (files or {}) else "MISSING (not supplied to this check)"} for s_ in shas if s_]


def _quote_on(files, sha, quote) -> str:
    """R03-37 W04: an author's quotation rechecked on the exact bytes the recipient supplied; otherwise it stays the author's assertion."""
    f = (files or {}).get(sha)
    if f is None or f["raw"].startswith(b"%PDF"):
        return "AUTHOR_ASSERTED"
    from v9.delta import etfcmp_view as EC, passages as PS
    return "FOUND" if EC._norm(quote) in EC._norm(PS.text_view(f["raw"])["text"]) else "NOT_FOUND"


def _pin_problem(key_, cur: set, history: dict | None) -> dict:
    """R03-28 W01 d: why a pinned plan version cannot be used here (typed; never replaced by the current version)."""
    h = history or {}
    if key_ in (h.get("bad") or {}):
        return {"state": "NOT_REPRODUCIBLE_PLAN_MISMATCH", "plan": f"{key_[0]}@{key_[1]}", "why": h["bad"][key_]}
    why = (h.get("missing") or {}).get(key_)
    return {"state": "NOT_REPRODUCIBLE_PLAN_MISSING", "plan": f"{key_[0]}@{key_[1]}", "missing": f"{key_[0]}@{key_[1]}",
            "why": f"the exporter could not carry it ({why})" if why else "the plan version this record was saved on is not in this package"}


def _revision_disagreements(part: list, plans_by: dict, citations: list | None) -> list:
    """R03-42 wi (R0342-WI-08): a source revision states the value each child it created was given; where that child is carried in the same
    package, the statement must agree with the child itself (a damaged or edited revision record is not shown REPRODUCED)."""
    cits = {a.get("id"): ((a.get("record") or {}).get("body") or {}) for a in citations or [] if isinstance(a, dict)}; out = []
    for x in part:
        if not isinstance(x, dict) or x.get("disposition") != "CHILD_CREATED" or not isinstance(x.get("child"), str) or "@" not in x["child"]:
            continue
        if x.get("kind") == "CITATION_CONTEXT" and x["child"] in cits and isinstance(x.get("derived"), dict) and "value" in x["derived"]:
            cv = (cits[x["child"]].get("citation") or {}).get("value")
            if cv is not None and str(cv) != str(x["derived"]["value"]):
                out.append({"key": x["key"], "child": x["child"], "stated": x["derived"]["value"], "carried": cv})
        elif x.get("kind") == "FUNDING_PLAN":
            ci, cr = x["child"].rsplit("@", 1); pb = plans_by.get((ci, int(cr))) if cr.isdigit() else None
            if not isinstance(pb, dict):
                continue
            amounts = {o.get("id"): o.get("amount") for o in pb.get("obligations") or []} | {o.get("id"): o.get("amount") for o in pb.get("receipts") or []} | {o.get("key"): o.get("amount") for o in (pb.get("opening") or {}).get("pools") or []}
            acts = {a.get("id"): a for a in pb.get("actions") or [] if isinstance(a, dict)}
            for ch in x.get("changes") or []:                                   # IR42-206/307: every change resolved by item id, with its field
                if not isinstance(ch, dict) or not isinstance(ch.get("item"), str) or not isinstance(ch.get("field"), str):
                    continue
                iid = ch["item"].split(":", 1)[0]
                if iid in amounts:
                    if ch["field"] != "amount":
                        continue
                    held = amounts[iid]
                elif iid in acts:                                               # IR42-404: any action field srcrev writes (gross, amount, principal, cash/share/total_principal …)
                    held = acts[iid].get(ch["field"])
                else:
                    out.append({"key": x["key"], "child": x["child"], "item": ch["item"], "stated": ch.get("new"), "carried": None}); continue
                if str(held) != str(ch.get("new")):
                    out.append({"key": x["key"], "child": x["child"], "item": ch["item"], "stated": ch.get("new"), "carried": held})
    return out


def verify_drafts16(d16: dict, plans: list, files: dict | None = None, history: dict | None = None, citations: list | None = None) -> dict:
    """Recipient recomputation of R03-16 drafts from the records themselves: ETF relationship views, revision diffs and sensitivity rows.
    Author labels are assertions; a tampered label with recomputed outer hashes cannot replace these recomputations."""
    from v9.delta import etfrel as ER, fplan as FP, srcrev as SR
    recs = d16.get("records") or []; rows = []
    holdings = {r["body"]["fund"]: r["body"] for r in recs if r["kind"] == "ETF_HOLDINGS"}
    hver = {r["body"]["fund"]: {"id": r["id"], "rev": r["revision"]} for r in recs if r["kind"] == "ETF_HOLDINGS"}      # R03-39 wc: the carried version of each fund's snapshot
    plans_by = {(p["id"], p["revision"]): p["body"] for p in plans}; cur = set(plans_by)
    plans_by |= dict((history or {}).get("ok") or {})                            # R03-28 W01: earlier versions carried with their own verified bytes
    from v9.delta import fplan as FP_
    ver = lambda k: "CURRENT" if k in cur else "HISTORICAL"
    def _res_of(pb):
        rr = FP_.run(pb); return {"first_unpaid": first_unpaid(rr), "claim": rr["claim"]["state"]}
    for r in recs:
        b = r["body"]; key = f'{r["id"]}@{r["revision"]}'
        try:
            if r["kind"] == "COMPANY_LINK":
                moved = {f: v_ for f, v_ in sorted((b.get("snapshots") or {}).items()) if f in hver and (v_.get("id"), v_.get("rev")) != (hver[f]["id"], hver[f]["rev"])}
                if moved:                                                        # R03-39 wc: saved on a holdings version the package does not carry (a later one replaced it)
                    rows.append({"record": key, "kind": r["kind"], "state": "NOT_REPRODUCIBLE_HOLDINGS_VERSION_NOT_CARRIED", "fund": b.get("fund"), "company": b.get("company"), "author_relationship": b.get("relationship"),
                                 "pinned": {f: f'{v_.get("id")}@{v_.get("rev")}' for f, v_ in moved.items()}, "carried": {f: f'{hver[f]["id"]}@{hver[f]["rev"]}' for f in moved},
                                 "why": "the link was saved on an earlier holdings version; a package carries the current version only, so this link is not recomputed (recheck it and save a new version)", "sources": _d16_sources(r, holdings, files)})
                    continue
                v = ER.look_through(holdings, b["fund"], b["company"], cutoff=b.get("cutoff")) if b.get("fund") in holdings else None
                row = {"record": key, "kind": r["kind"], "state": "NOT_REPRODUCIBLE_HOLDINGS_MISSING" if v is None else ("REPRODUCED" if v["view_digest"] == b.get("view_digest") else "NOT_REPRODUCED"), "author_relationship": b.get("relationship"), "recipient_relationship": ER.company_link(v, {})["relationship"] if v else None}
                if v is not None and b.get("details") is not None:                 # R03-26 W02: lines, references and assumptions recomputed from the carried snapshot
                    from v9.delta import etf_view as EV
                    again = EV.details(holdings, b["fund"], b["company"], b.get("condition"))
                    row.update({"fund": b["fund"], "company": b["company"], "holdings_as_of": again["holdings_as_of"], "condition_date": again["condition_date"], "lines": again["lines"], "references": again["references"], "economic_exposure_through_swaps": again["economic_exposure_through_swaps"],
                                "assumptions": again["assumptions"], "details_match_author": again == b["details"], "condition_kind": (b.get("condition") or {}).get("kind") or ("FUNDING_PLAN" if (b.get("condition") or {}).get("plan") else None), "condition_is": "AUTHOR_ASSERTED (the quotation is rechecked only on supplied bytes)"})
                    if again != b["details"]:
                        row["state"] = "NOT_REPRODUCED"
                rows.append(row | {"sources": _d16_sources(r, holdings, files)})
            elif r["kind"] == "SOURCE_REVISION" and (b.get("root") or {}).get("mode") != "DOCUMENT":
                c = b.get("content") or {}; d = SR.diff(c.get("old_snapshot") or {}, c.get("new_snapshot") or {}, cutoff=c.get("cutoff"))
                rows.append({"record": key, "kind": r["kind"], "state": "REPRODUCED" if (d["class"], d["support"]) == ((b.get("diff") or {}).get("class"), (b.get("diff") or {}).get("support")) else "NOT_REPRODUCED", "author_class": (b.get("diff") or {}).get("class"), "recipient_class": d["class"],
                             "unresolved_carried": len(b.get("unresolved") or [])})
            elif r["kind"] == "ETF_HOLDINGS":                                    # R03-26 W03: coverage recomputed from the carried positions
                try:
                    cov = ER.coverage_summary(b)
                except DeltaRefusal as exc_:
                    cov = {"state": "NOT_SUMMARIZED", "code": exc_.code}
                rows.append({"record": key, "kind": r["kind"], "state": "CARRIED (input data)", "fund": b.get("fund"), "as_of": b.get("as_of"), "weight_basis": b.get("weight_basis"), "coverage": cov, "sources": _d16_sources(r, holdings, files)})
            elif r["kind"] == "NOTE" and b.get("schema") == ETF_RETURN_CMP_SEMANTICS:   # R03-26 W01: the comparison recomputed from the carried observations
                from v9.delta import etf as EF
                rp = EF.reproduce_returns(b); again = rp["again"]                # IR42-04: a later rule is named, not reported as altered data
                rows.append({"record": key, "kind": "ETF_RETURN_COMPARISON", "state": rp["state"], "later_rules": rp["rules"], "result": again["state"], "stored_result": (b.get("result") or {}).get("state"),
                             "funds": [b["a"]["fund"], b["b"]["fund"]], "values": again["values"], "incompatible": again["incompatible"], "limited": again["limited"], "assumptions": again["assumptions"], "difference_pp": again["difference_pp"],
                             "hedging": EF.hedging_basis(b["a"], b["b"]),                     # R03-43 xk (WF-06): recomputed, never read from the carried result
                             "fictional": [bool((b[k].get("source") or {}).get("fictional")) for k in ("a", "b")], "sources": _d16_sources(r, holdings, files)})
            elif r["kind"] == "NOTE" and b.get("schema") == DATED_EVIDENCE_SEMANTICS:    # R03-37 W04: states recomputed from the carried statements; quotations are rechecked only on supplied bytes
                from v9.delta import dated_evidence as DE
                again = DE.evaluate(DE.check(b)); at = again["at_cutoff"] or again["all_documents"]
                rows.append({"record": key, "kind": "DATED_EVIDENCE", "type": b["type"], "subject": b["subject"], "title": b["title"], "state": "REPRODUCED" if again == b.get("result") and "NOT_FOUND" not in [_quote_on(files, x["source"]["doc_sha256"], x["quote"]) for x in b["statements"]] else "NOT_REPRODUCED", "cutoff": b.get("cutoff"), "result": at.get("outcome") or at["state"],
                             "event_date": at.get("event_date"), "proposed_dates": at.get("proposed_dates"), "open": at.get("open"), "document_dates": [x["document_date"] or (", ".join(x.get("document_dates_recorded") or []) or None) for x in at["statements"]], "quotations": [_quote_on(files, x["source"]["doc_sha256"], x["quote"]) for x in b["statements"]], "sources": _d16_sources(r, holdings, files)})
            elif r["kind"] == "NOTE" and b.get("schema") in CONTENT_SEMANTICS:          # R03-37 W03: digests and binding rechecked; a recipient's copy starts undecided
                from v9.delta import content_review as CRV
                rows.append(CRV.verify_package(recs, r, files))            # R03-43 xh: carried sources matched by hash to supplied copies
            elif r["kind"] == "SENSITIVITY":
                k_ = (b["plan"]["id"], b["plan"]["revision"]); pb = plans_by.get(k_)
                base_row = {"record": key, "kind": r["kind"], "plan": f"{k_[0]}@{k_[1]}", "tested": len(b.get("tested") or []), "total": b.get("total"), "excluded": len(b.get("excluded") or []), "complete": b.get("complete")}
                if pb is None:
                    rows.append(base_row | _pin_problem(k_, cur, history)); continue
                if b.get("plan_digest") and FP_.digest(pb) != b["plan_digest"]:          # R03-28 W01 d: the run's own pin of the version's content
                    rows.append(base_row | {"state": "NOT_REPRODUCIBLE_PLAN_MISMATCH", "why": "the carried plan version does not match the version this run was saved on", "plan_version": ver(k_)}); continue
                s = pb.get("sensitivity") or {}; axes = [(a["name"], a["values"]) for a in s.get("axes") or []]
                again = SR.sensitivity(pb, axes, SR.apply_spec(s), cap=len(b.get("tested") or []))
                rows.append(base_row | {"state": "REPRODUCED" if [x["outcome"] for x in again["tested"]] == [x["outcome"] for x in b.get("tested") or []] else "NOT_REPRODUCED", "plan_version": ver(k_)} | _res_of(pb))
            elif r["kind"] == "NOTE" and b.get("schema") == FTERMS_SEMANTICS:         # R03-49 wd: both readings recomputed from the carried plan version
                from v9.delta import fterms as FTM
                k_ = (b["plan"]["id"], b["plan"]["rev"]); pb = plans_by.get(k_)
                base_row = {"record": key, "kind": r["kind"], "what": "FINANCING_TERMS", "plan": f"{k_[0]}@{k_[1]}", "debt": b.get("debt") is not None, "dilution": b.get("dilution") is not None}
                if pb is None:
                    rows.append(base_row | _pin_problem(k_, cur, history)); continue
                rp = FTM.replay(None, r, plan_body=pb)
                rows.append(base_row | {"state": rp["state"], "plan_version": ver(k_)} | ({"why": "the carried plan version does not match the version these terms were saved on"} if rp["state"] == "NOT_REPRODUCIBLE_PLAN_MISMATCH" else {})
                            | ({"dilution_totals": rp["dilution_totals"], "potential_total": rp["potential_total"]} if "dilution_totals" in rp else {}))
            elif r["kind"] == "NOTE" and b.get("schema") == "yuclaw.funding-brief/1":
                k_ = (b["plan"]["id"], b["plan"]["rev"]); pb = plans_by.get(k_)
                base_row = {"record": key, "kind": r["kind"], "what": "FUNDING_BRIEF", "plan": f"{k_[0]}@{k_[1]}"}
                if pb is None:
                    rows.append(base_row | _pin_problem(k_, cur, history)); continue
                states = [{"item": s_["item"], "ref": s_["context"], "state": s_["state"], "current": s_["state"]} for s_ in b.get("sources") or []]     # the author's context states (assertions)
                again = FP.run(pb, context_states=states)
                if FP.digest(pb) != b["plan"]["digest"]:                             # a current plan keeps its recorded row state (old packages are not reinterpreted)
                    rows.append(base_row | {"state": "NOT_REPRODUCIBLE_PLAN_MISMATCH" if ver(k_) == "HISTORICAL" else "NOT_REPRODUCED", "why": "the carried plan version does not match the version this brief was saved on", "plan_version": ver(k_)}); continue
                ok = again["result_digest"] == b.get("result_digest")
                rows.append(base_row | {"state": "REPRODUCED" if ok else "NOT_REPRODUCED", "context_states": "AUTHOR_ASSERTED", "plan_version": ver(k_), "first_unpaid": first_unpaid(again), "claim": again["claim"]["state"]})
            elif r["kind"] == "SOURCE_REVISION" and b.get("semantics") == "yuclaw.source-revision-semantics/2" and (b.get("root") or {}).get("mode") == "DOCUMENT":
                part = b.get("partition") or []; man = b.get("manifest") or {}
                closed = len({x["key"] for x in part}) == len(part) == man.get("union") == sum((man.get("dispositions") or {}).values()) and all(x.get("disposition") in ("CHILD_CREATED", "UNRESOLVED", "UNKNOWN_IMPACT", "NOT_VERSIONED_BY_DESIGN", "OUT_OF_PROJECT") for x in part)
                dis = _revision_disagreements(part, plans_by, citations)
                rows.append({"record": key, "kind": r["kind"], "state": "REPRODUCED" if closed and not dis else "NOT_REPRODUCED", "check": "partition closed: one disposition per member; each value it states for a carried child agrees with that child; children replay as plans/briefs", "completeness": b.get("completeness")}
                            | ({"disagreements": dis, "why": "the revision record states a value its carried child does not hold"} if dis else {}))
            else:
                rows.append({"record": key, "kind": r["kind"], "state": "CARRIED (input data)"})
        except DeltaRefusal as exc:
            rows.append({"record": key, "kind": r["kind"], "state": "REFUSED", "code": exc.code})
    bad = [x for x in rows if x["state"] in ("NOT_REPRODUCED", "REFUSED", "NOT_REPRODUCIBLE_PLAN_MISMATCH")]
    later = [x for x in rows if x["state"] == "RECOMPUTED_UNDER_LATER_RULE"]      # IR42-205: a different answer under a later rule is not "reproduced"
    cannot = [x for x in rows if str(x["state"]).startswith("NOT_REPRODUCIBLE")]   # IR42-306: a row that could not be recomputed here is not "reproduced"
    return {"state": "NONE" if not rows else ("NOT_REPRODUCED" if bad else ("NOT_ALL_REPRODUCIBLE" if cannot else ("RECOMPUTED_UNDER_LATER_RULE" if later else "REPRODUCED"))), "rows": rows, "rule": "recomputed here from the records; author labels are assertions"}


# R03-42 wb (IR41-S2-07): ONE rule for a checkpoint package, used by the page (/project/package?ck=) and the CLI (project-export --checkpoint)
def export_checkpoint(desk, rec: dict, ck: dict) -> bytes:
    """A checkpoint package: /1 as before, unless it carries a calendar whose from_per_to rate the /1 format cannot declare; such a checkpoint
    travels as /3, which declares payment-calendar/3 (builds before R03-40 refuse it instead of multiplying the rate)."""
    quoted = _undeclared_quotation(_collect(desk, ck["body"]["members"], ck))
    return export3(desk, rec, ck) if quoted else export(desk, rec, ck)
