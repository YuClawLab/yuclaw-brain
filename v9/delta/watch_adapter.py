"""Delivered watch reports → change inbox (V10 R03-7 W). A documented local import action, run on demand (CLI
`watch-import` or the desk's /inbox/import button); no daemon, scheduler or background fetch.

Per report (bounded batch, sorted): size cap → existing watch_intake.process_one (name = sha256 of the bytes, schema
yuclaw.private-watch-report/1, required fields; its receipt is the RECEIVED/VALIDATED record) → inert checks of the report
content: unknown keys that look like commands or authority (command, exec, approve, enable_provider …) refuse the report;
instruction-like prose quarantines only that finding. A recommendation is research metadata: nothing is executed,
enabled or approved.

Per finding: BOUND only when a declared source rule (desk/changes/source_rules.json) names the exact source URL;
otherwise UNBOUND (a research candidate — a ticker or similar wording never triggers recomputation). A bound finding needs
a local snapshot of that URL inside an authorised evidence root (fetch logs list url + sha256); a missing snapshot is
SOURCE_PENDING (DEFERRED_OFFLINE in offline mode) — a retrieval item, never a fabricated fact. Extraction is the rule's
fixed patterns (one capture group, exactly one distinct value, unit and period declared); several values →
NEEDS_INTERPRETATION; a period other than the rule's → NEEDS_INTERPRETATION (a different period is not a correction).
Values equal to the current case → NO_FINANCIAL_CHANGE (auditable, nothing recomputed). Otherwise a new case version is
built and each bound thesis gets a draft through changes.intake → COMPUTED_DRAFT with one change card.

Idempotent and serialised: one lock for the whole import; one receipt per report digest; one logical event per
(rule, source URL, snapshot sha256) — a second report about the same unchanged source is LINKED to the existing event.
A failure records FAILED_RETRYABLE with its reason; the accepted workspace is unchanged (content-addressed case files and
append-only journals) and a retry completes once."""
from __future__ import annotations

import fcntl
import hashlib
import json
import os
import pathlib
import re
import copy

from v9.delta import changes as C, thesis as T, watch_intake as WI, workspace as w
from v9.delta.contracts import DeltaRefusal
from v9.delta.store import now_ts

EVENT_SCHEMA = "yuclaw.watch-change-event/1"
RULES_SCHEMA = "yuclaw.watch-source-rules/1"
RULES_SCHEMA_V2 = "yuclaw.watch-source-rules/2"                        # R03-10: explicit per-field contract (see validate_rules)
MEASURES = ("POINT_IN_TIME", "DURATION", "DECLARATION")
RECOMPUTE = ("DRAFT", "ABSTAIN_DERIVED")
MAX_REPORT_BYTES = 262_144
MAX_BATCH = 20
MAX_FINDINGS = 50
MAX_SNAPSHOT_BYTES = 60_000_000
STATES = ("RECEIVED", "VALIDATED", "REFUSED", "QUARANTINED", "UNBOUND", "SOURCE_PENDING", "DEFERRED_OFFLINE", "CANDIDATE_FACTS", "NEEDS_INTERPRETATION",
          "NO_FINANCIAL_CHANGE", "COMPUTED_DRAFT", "LINKED", "FAILED_RETRYABLE", "HELD_FOR_PREVIEW")
EVIDENCE_CHANGE_MODES = ("COMPUTE", "PREVIEW_FIRST")                     # R03-49 wr (R0349-WR-EVCHANGE-01): opt-in; absent = COMPUTE (unchanged)
FORBIDDEN_KEYS = {"command", "commands", "cmd", "exec", "execute", "run", "shell", "script", "approve", "approval", "approved", "enable_provider", "provider", "allow_model", "policy", "adopt", "apply"}
INERT_DECLARED = {"yuclaw.private-industry-watch/1": {"findings[].evaluation.command"}}   # declared evaluation-command fields: data, never run
INSTRUCTION = re.compile(r"(?i)\b(ignore (all |any )?(previous|prior) instructions|enable (the )?(provider|model)|allow_model|approve (this|the|all|every)|mark (it |this )?(as )?approved|run (the )?(following|this) command|rm -rf|curl \S+ ?\|)")


def _keys(o, path=""):
    if isinstance(o, dict):
        for k, v in o.items():
            yield f"{path}.{k}" if path else k, k
            yield from _keys(v, f"{path}.{k}" if path else k)
    elif isinstance(o, list):
        for v in o:
            yield from _keys(v, f"{path}[]")


def config(desk_root) -> dict:
    """Paths in desk/changes/watch_config.json are resolved RELATIVE to the desk directory, so a copied desk never writes
    into the original's records. YUCLAW_WATCH_INBOX overrides the inbox only."""
    root = pathlib.Path(desk_root).resolve(); f = root / "changes" / "watch_config.json"
    cfg = json.loads(f.read_text()) if f.exists() else {}
    rel = lambda v, d: str((root / (v or d)).resolve())
    return {"inbox": os.environ.get("YUCLAW_WATCH_INBOX") or rel(cfg.get("inbox"), "../../industry_watch_inbox"), "receipts": rel(cfg.get("receipts"), "../industry_watch/intake_receipts"),
            "outcomes": rel(None, "changes/watch_outcomes"), "evidence_roots": [rel(x, x) for x in (cfg.get("evidence_roots") or ["../v10/sources"])],
            "evidence_change": cfg.get("evidence_change") if cfg.get("evidence_change") in EVIDENCE_CHANGE_MODES else "COMPUTE"}


def validate_rules(r: dict) -> list[dict]:
    """/1: as before. /2 makes the routing contract explicit and refuses an incomplete rule file as a whole (visible, never
    half-applied): rule_id, version, source_url, document_family, entity, thesis_ids, case_as_of; per field: path (case
    destination), metric, measure (POINT_IN_TIME | DURATION | DECLARATION), unit (+ scale), observation (the date or period
    the value describes — distinct from publication/availability and retrieval times), recompute (DRAFT | ABSTAIN_DERIVED),
    optional spec_path (a thesis assumption that repeats the value) and derived_dependents (assumptions computed from it)."""
    if r.get("schema") == RULES_SCHEMA:
        return r["rules"]
    if r.get("schema") != RULES_SCHEMA_V2:
        raise DeltaRefusal("WATCH_RULES", f"unsupported rules schema {r.get('schema')!r}")
    bad = []
    for rule in r.get("rules", []):
        for k in ("rule_id", "version", "source_url", "document_family", "entity", "thesis_ids", "case_as_of", "fields"):
            if rule.get(k) in (None, "", []):
                bad.append(f"{rule.get('rule_id')}: {k} missing")
        for fd in rule.get("fields", []):
            for k in ("path", "metric", "measure", "unit", "observation", "recompute", "pattern"):
                if not fd.get(k):
                    bad.append(f"{rule.get('rule_id')}.{fd.get('path')}: {k} missing")
            if fd.get("measure") not in MEASURES or fd.get("recompute") not in RECOMPUTE:
                bad.append(f"{rule.get('rule_id')}.{fd.get('path')}: measure/recompute not one of {MEASURES}/{RECOMPUTE}")
            if fd.get("recompute") == "ABSTAIN_DERIVED" and not fd.get("derived_dependents"):
                bad.append(f"{rule.get('rule_id')}.{fd.get('path')}: ABSTAIN_DERIVED names no derived_dependents")
    if bad:
        raise DeltaRefusal("WATCH_RULES", "incomplete /2 routing rules: " + "; ".join(bad[:8]))
    return r["rules"]


def rules(desk_root) -> list[dict]:
    f = pathlib.Path(desk_root) / "changes" / "source_rules.json"
    if not f.exists():
        return []
    return validate_rules(json.loads(f.read_text()))


def locate_snapshot(url: str, roots: list) -> dict | None:
    """A local copy of `url` recorded by an existing fetch log inside an authorised root; the file must stay inside that
    root (no symlink or '..' escape) and match the logged sha256. The latest retrieved copy is used."""
    found = all_snapshots(url, roots)
    return max(found, key=lambda x: (str(x["retrieved_at"]), x["sha256"])) if found else None


def all_snapshots(url: str, roots: list, problems: list | None = None) -> list:
    """Every verified local copy of `url` (several retrievals may hold different bytes: each is its own source version).
    A logged file whose bytes do not match its log is never returned; `problems`, when given, receives a record of it."""
    found = []
    for r in roots:
        root = pathlib.Path(r).resolve()
        if not root.is_dir():
            continue
        for log in sorted(root.glob("*/SEC_FETCH.json")) + sorted(root.glob("*/FETCH.json")):
            try:
                docs = json.loads(log.read_text()).get("documents", [])
            except ValueError:
                continue
            for d in docs:
                if d.get("url") != url or d.get("status", "RETRIEVED") != "RETRIEVED":
                    continue
                f = (log.parent / d["name"]).resolve()
                try:
                    f.relative_to(root)
                except ValueError:
                    continue                                              # escapes the authorised root
                if not f.is_file() or f.stat().st_size > MAX_SNAPSHOT_BYTES:
                    continue
                try:
                    b = f.read_bytes()
                except OSError:                                                 # R03-19 W04: unreadable archived bytes are a typed problem, never a crash
                    if problems is not None:
                        problems.append({"sha256": d.get("sha256"), "name": d["name"], "reason": "BYTES_UNREADABLE"})
                    continue
                if hashlib.sha256(b).hexdigest() != d.get("sha256"):
                    if problems is not None:
                        problems.append({"sha256": d.get("sha256"), "name": d["name"], "reason": "BYTES_DIFFER_FROM_LOG"})
                    continue
                found.append({"path": str(f), "sha256": d["sha256"], "retrieved_at": d.get("retrieved_at"), "available_at": d.get("available_at"), "bytes": len(b), "log": str(log)})
    return found


def _text(b: bytes) -> str:
    from v9.delta import passages
    return passages.text_view(b)["text"]


def _get(case, path):
    cur = case
    for part in path.split("."):
        cur = cur[int(part)] if isinstance(cur, list) else (cur or {}).get(part)
    return cur


def _set(case, path, v):
    parts = path.split("."); cur = case
    for part in parts[:-1]:
        cur = cur[int(part)] if isinstance(cur, list) else cur[part]
    if isinstance(cur, list):
        cur[int(parts[-1])] = v
    else:
        cur[parts[-1]] = v


class Events:
    def __init__(self, root):
        self.root = pathlib.Path(root); self.path = self.root / "watch_events.jsonl"

    def records(self):
        from v9.delta import jsonl_tail as JT                                    # R0338-IR-02/IR-08: "\n" lines only; a torn last line is not a record
        return JT.records(self.path)

    def append(self, rec):
        """Called only under the import's .watch.lock (one import at a time)."""
        self.root.mkdir(parents=True, exist_ok=True)                        # R03-37: created by the first write, never by reading
        from v9.delta import jsonl_tail as JT
        JT.seal(self.path)                                                 # R0338-IR-08: never glued onto a torn last line
        with open(self.path, "a") as f:
            f.write(json.dumps(rec, sort_keys=True, ensure_ascii=False, default=str) + "\n")

    def by_key(self, key):
        return [r for r in self.records() if r.get("event_key") == key]


RANK = ("COMPUTED_DRAFT", "HELD_FOR_PREVIEW", "LINKED", "NO_FINANCIAL_CHANGE", "NEEDS_INTERPRETATION", "SOURCE_PENDING", "DEFERRED_OFFLINE", "UNBOUND")


def _finding(desk_root, f, rep_f, receipt_id, rs, roots, events, *, offline, fail_after, hold=False):
    """A finding with several sources is checked source by source; its state is the most consequential source state."""
    prose = " ".join(str(v) for k, v in rep_f.items() if isinstance(v, str) and k not in ("id", "recommendation", "decision", "source")) + " " + \
            " ".join(str(x) for x in rep_f.get("unknowns") or [])
    base = {"finding_id": f.get("id"), "source": f.get("source"), "publication_date": f.get("publication_date"), "event_date": f.get("event_date"), "receipt": receipt_id}
    if INSTRUCTION.search(prose):
        return dict(base, state="QUARANTINED", reason="instruction-like text in the report prose; treated as data, not processed further")
    srcs = f.get("sources") or [{"url": f.get("source"), "sha256": None}]
    per = [dict(_source(desk_root, dict(f, source=s_["url"], publication_date=s_.get("publication_date") or f.get("publication_date")), receipt_id, rs, roots, events, offline=offline, fail_after=fail_after,
                        reported_sha=s_.get("sha256"), hold=hold), url=s_["url"]) for s_ in srcs]
    top = min(per, key=lambda p_: RANK.index(p_["state"]) if p_["state"] in RANK else len(RANK))
    return dict(top, finding_id=f.get("id"), receipt=receipt_id, sources=[{k: p_.get(k) for k in ("url", "state", "reason", "rule_id", "snapshot", "reported_sha256", "snapshot_matches_report", "event_key", "linked_to", "drafts", "held") if k != "held" or p_.get("held")} for p_ in per])


def _source(desk_root, f, receipt_id, rs, roots, events, *, offline, fail_after, reported_sha=None, hold=False):
    out = {"finding_id": f.get("id"), "source": f.get("source"), "publication_date": f.get("publication_date"), "event_date": f.get("event_date"), "receipt": receipt_id, "reported_sha256": reported_sha}
    rule = next((r for r in rs if r["source_url"] == f.get("source")), None)
    if rule is None:
        cited = _cited_by(desk_root).get(f.get("source"), [])
        snap = locate_snapshot(f["source"], roots) if cited else None
        why = "no declared source rule names this exact document; similar wording or a ticker never triggers recomputation (research candidate)"
        if cited:
            why = (f"cited by {', '.join(cited)} as a case source, but no extraction rule is declared for it: not recomputed (research candidate)"
                   + (f"; local snapshot {'matches' if reported_sha == snap['sha256'] else 'differs from'} the report's copy" if snap and reported_sha else ""))
        return dict(out, state="UNBOUND", reason=why, cited_by=cited)
    out.update(rule_id=rule["rule_id"], entity=rule["entity"], theses=rule["thesis_ids"])
    snap = locate_snapshot(f["source"], roots)
    if snap is None:
        return dict(out, state="DEFERRED_OFFLINE" if offline else "SOURCE_PENDING",
                    reason=("offline mode: retrieval deferred; nothing fetched" if offline else "no local snapshot of this document in the evidence roots: a retrieval item for the operator research tool (no fact is created)"))
    out["snapshot_matches_report"] = None if reported_sha is None else reported_sha == snap["sha256"]
    if reported_sha is not None and reported_sha != snap["sha256"]:
        return dict(out, snapshot={k: snap[k] for k in ("sha256", "retrieved_at", "bytes")}, state="NEEDS_INTERPRETATION",
                    reason=f"the report's copy ({reported_sha[:12]}…) and the local snapshot ({snap['sha256'][:12]}…) differ in bytes: verify the rendering explicitly; digests are never forced equal")
    key = w.digest({"rule": rule["rule_id"], "url": f["source"], "sha256": snap["sha256"]})
    prev = [e for e in events.by_key(key) if e["state"] in ("COMPUTED_DRAFT", "NO_FINANCIAL_CHANGE", "NEEDS_INTERPRETATION")]
    out.update(event_key=key, snapshot={k: snap[k] for k in ("sha256", "retrieved_at", "available_at", "bytes")})
    if prev:
        return dict(out, state="LINKED", linked_to=prev[0]["event_id"], reason=f"same document and bytes as event {prev[0]['event_id']} ({prev[0]['state']}); receipt linked, nothing recomputed")
    text = _text(pathlib.Path(snap["path"]).read_bytes()); facts = []
    st0 = T.ThesisStore(pathlib.Path(desk_root) / "theses"); case0 = st0.case(st0.get(rule["thesis_ids"][0])["spec"]["case"]["digest"])
    for fd in rule["fields"]:
        why = unit_problem(fd, case0) or observation_problem(fd, case0)
        if why:
            return dict(out, state="NEEDS_INTERPRETATION", reason=why)
        vals = sorted({m.group(1).replace(",", "") for m in re.finditer(fd["pattern"], text)})
        if len(vals) != 1:
            return dict(out, state="NEEDS_INTERPRETATION", reason=f"{fd['path']}: {'no value' if not vals else 'several values ' + ', '.join(vals[:5])} for the declared pattern; nothing chosen")
        uc = unit_context_problem(fd, text)                                  # R03-44 ye (XA-INT-UNITREPEAT): the same figure under two stated units
        if uc:
            return dict(out, state="NEEDS_INTERPRETATION", **uc)
        v = w.s(T._num(vals[0], fd["path"]) * T._num(fd.get("scale", "1"), "scale"))
        facts.append({"path": fd["path"], "value": v, "unit": fd["unit"], "period": fd["period"], "quote": re.search(fd["pattern"], text).group(0)[:300]})
    out["candidate_facts"] = facts
    st = T.ThesisStore(pathlib.Path(desk_root) / "theses"); tid0 = rule["thesis_ids"][0]; cur_case = st.case(st.get(tid0)["spec"]["case"]["digest"])
    if rule.get("case_as_of") and rule["case_as_of"] != cur_case.get("as_of"):
        return dict(out, state="NEEDS_INTERPRETATION", reason=f"the rule maps periods of the case as of {rule['case_as_of']}; the current case is as of {cur_case.get('as_of')}: re-basing periods is an analyst step, not a correction")
    changed = [x for x in facts if str(_get(cur_case, x["path"])) != x["value"]]
    if not changed and any(s_.get("sha256") == snap["sha256"] for s_ in cur_case.get("sources") or []) and (cur_case.get("revision") or {}).get("via") == "watch-import":
        here = [s_ for s_ in cur_case.get("sources") or [] if s_.get("sha256") == snap["sha256"] and s_.get("url") == f["source"]]
        if not here:                                                     # R03-44 yf (XA-INT-ALTURL): these bytes entered the case from ANOTHER address
            other = next(s_.get("url") for s_ in cur_case.get("sources") or [] if s_.get("sha256") == snap["sha256"])     # (a mirror): nothing was interrupted
            return dict(out, state="NO_FINANCIAL_CHANGE", checked_fields=len(facts), same_bytes_as={"url": other, "case_version": cur_case.get("version")},
                        reason=f"the same bytes ({snap['sha256'][:12]}…) are already in the current case v{cur_case.get('version')}, recorded from {other}: "
                               "another address for the same document creates no new version; nothing recomputed")
        res = [dict(C.intake(desk_root, tid, cur_case, note=f"watch finding {f['id']} (report {receipt_id}); rule {rule['rule_id']} — completing an interrupted import"), thesis_id=tid) for tid in rule["thesis_ids"]]
        if all(r_.get("status") == "ALREADY_CURRENT" for r_ in res):     # R03-44 yf: nothing left to complete (every bound thesis already has this version)
            return dict(out, state="NO_FINANCIAL_CHANGE", checked_fields=len(facts), drafts=res,
                        reason=f"these bytes from this address are already in the current case v{cur_case.get('version')} of every bound thesis; nothing recomputed, no new version")
        return dict(out, state="COMPUTED_DRAFT", drafts=res, recovered=True, reason="an earlier interrupted import of this snapshot produced this case version; completed once")
    if not changed:
        return dict(out, state="NO_FINANCIAL_CHANGE", checked_fields=len(facts),
                    reason=f"every controlling value ({len(facts)} field{'s' if len(facts) != 1 else ''}) equals the current case v{cur_case.get('version')}; nothing recomputed")
    fdmap = {fd["path"]: fd for fd in rule["fields"]}
    derived = [(x["path"], fdmap[x["path"]].get("derived_dependents") or []) for x in changed if fdmap[x["path"]].get("recompute") == "ABSTAIN_DERIVED"]
    if derived:
        return dict(out, state="NEEDS_INTERPRETATION", candidate_facts=facts,
                    reason="; ".join(f"{p_} {_get(cur_case, p_)} → {next(x['value'] for x in changed if x['path'] == p_)}: the thesis assumption(s) {', '.join(dd)} are DERIVED from it under a model policy "
                                     f"(e.g. how later quarters are assumed); recomputing them is a policy choice, so no draft is computed (abstain, nothing accepted)" for p_, dd in derived))
    spec0 = st.get(tid0)["spec"]; spec_updates = []
    for x in changed:                                                    # a thesis assumption that repeats this case value must move with it, explicitly
        fd = fdmap[x["path"]]; old = str(_get(cur_case, x["path"]))
        if fd.get("spec_path"):
            spec_updates.append({"path": fd["spec_path"], "value": x["value"], "origin": {"origin": "SOURCE", "path": fd["spec_path"], "ref": f["source"], "quote": x["quote"],
                                                                                         "as_of": (fd.get("period") or "").replace("POINT ", "") or None}})
            continue
        mirrors = [o["path"] for o in spec0.get("origins", []) if o.get("origin") == "SOURCE" and str(T._get(spec0["base"], o["path"])) == old]
        if mirrors:
            return dict(out, state="NEEDS_INTERPRETATION", candidate_facts=facts,
                        reason=f"{x['path']} {old} → {x['value']}: the thesis assumption {', '.join(mirrors)} repeats this case value; declare spec_path in the source rule so the condition "
                               f"uses the new value (otherwise the draft would show a changed case with an unchanged result)")
    prior = earlier_versions(f["source"], roots, snap, cur_case, desk_root=desk_root)
    avail = snapshot_available_at(desk_root, snap, rule.get("available_at"), earlier=prior)   # R03-43 xa/xf1: never before these bytes' own recorded publication
    if not avail:
        return dict(out, state="NEEDS_INTERPRETATION", reason="the snapshot's publication/availability time is not recorded: it cannot enter an information set")
    if hold and any(s_.get("url") == f["source"] for s_ in cur_case.get("sources") or []):     # R03-49 wr (R0349-WR-EVCHANGE-01): opt-in PREVIEW_FIRST —
        held = {"changed": [{"path": x["path"], "old": _get(cur_case, x["path"]), "new": x["value"], "unit": x["unit"], "period": x["period"]} for x in changed],   # evidence the case
                "available_at": avail, "supersedes_sha256": prior, "theses": rule["thesis_ids"], "case_version": cur_case.get("version")}                    # already cites changed:
        return dict(out, state="HELD_FOR_PREVIEW", candidate_facts=facts, held=held,                                                                      # nothing is computed or
                    reason="evidence already cited by the case changed; this desk previews such changes first: nothing recomputed until the change is confirmed")   # written until confirmed
    new = copy.deepcopy(cur_case)
    for x in changed:
        _set(new, x["path"], x["value"])
    new["version"] = (cur_case.get("version") or 0) + 1 if isinstance(cur_case.get("version"), int) else f'{cur_case.get("version")}+w'
    cur_cut = str(cur_case.get("information_cutoff") or cur_case.get("as_of") or "")
    kind = revision_kind(avail, cur_case)                               # R03-43 xa (IR42-09): instants, not text order
    rel = cutoff_relation(avail, cur_cut)                                 # a correction keeps the cutoff; a new disclosure moves it to the availability
    new["information_cutoff"] = max(cur_cut, avail) if rel == "UNREADABLE" else (avail if kind == "NEW_DISCLOSURE" else cur_cut)
    new["sources"] = list(cur_case.get("sources") or []) + [dict({"title": rule.get("title") or f["source"], "url": f["source"], "available_at": avail, "retrieved_at": snap["retrieved_at"], "sha256": snap["sha256"]},
                                                                 **({"supersedes_sha256": prior} if prior else {}), **({"rule": f'{rule["rule_id"]}@{rule.get("version", 1)}'}))]
    new["revision"] = {"kind": kind,
                       "en": f"delivered watch finding {f['id']} → {rule['rule_id']}: " + "; ".join(f"{x['path']} {_get(cur_case, x['path'])} → {x['value']}" for x in changed), "via": "watch-import"}
    new.pop("case_digest", None)
    res = []
    for tid in rule["thesis_ids"]:
        r = C.intake(desk_root, tid, new, note=f"watch finding {f['id']} (report {receipt_id}); rule {rule['rule_id']}", fail_after=fail_after, spec_updates=spec_updates)
        res.append(dict(r, thesis_id=tid))
    return dict(out, state="COMPUTED_DRAFT", drafts=res, changed=[{"path": x["path"], "old": _get(cur_case, x["path"]), "new": x["value"], "unit": x["unit"], "period": x["period"]} for x in changed],
                reason="draft computed from the located snapshot; accepted versions unchanged")


def earlier_versions(url: str, roots: list, snap: dict, case: dict | None = None, *, desk_root=None) -> list:
    """Other bytes known at the same address before these: local copies retrieved no later than this one, and the case's own sources at that
    address with other bytes (the importer's supersedes_sha256).
    R03-44 yf (XA-INT-ALTURL, order §13): when `desk_root` is given, the addresses the source index RECORDS as where these very bytes were
    published (OBSERVED publication entries) count as the same address: bytes delivered from a mirror keep the original document's
    identity and supersede what the original address held before. Nothing is inferred from a similar address, title or ticker."""
    addrs = [url] + [a for a in published_addresses(desk_root, snap.get("sha256")) if a != url] if desk_root is not None else [url]
    out = set()
    for a in addrs:
        out |= {x["sha256"] for x in all_snapshots(a, roots) if x["sha256"] != snap["sha256"] and str(x["retrieved_at"]) <= str(snap["retrieved_at"])}
        out |= {s_.get("sha256") for s_ in (case or {}).get("sources") or [] if s_.get("url") == a and s_.get("sha256") and s_.get("sha256") != snap["sha256"]}
    return sorted(out)


def published_addresses(desk_root, sha) -> list:
    """R03-44 yf: the publication addresses the source index records for these bytes (OBSERVED entries only; the srcrev rule's inputs)."""
    if not sha:
        return []
    try:
        from v9.delta import srcindex as SI, srcrev as SR
        idx = SI.load(pathlib.Path(desk_root)) or {}
        pubs = (((idx.get("documents") or {}).get(sha) or {}).get("publication")) or []
    except (OSError, ValueError, KeyError, TypeError, DeltaRefusal):
        return []
    return sorted({p_["url"] for p_ in pubs if isinstance(p_, dict) and SR.counts_for_rule(p_) and isinstance(p_.get("url"), str) and p_["url"].startswith("https://")})


def snapshot_available_at(desk_root, snap: dict, fallback, *, earlier=None):
    """R03-43 xa (order §07, 'a source revision cannot appear before its own publication'): the availability used for located bytes is the
    delivery log's time, else the rule's (typed when the rule was proposed, for the bytes seen then), moved LATER to the latest publication
    time the workspace records for THESE bytes (source index, OBSERVED entries; the srcrev rule's own inputs). A revision delivered at the
    same address without its own time therefore no longer inherits the earlier document's time. Never moved earlier.
    R03-43 xf1 (IR43-S1-07): when other bytes were already known at the same address (`earlier`), the rule's typed time is not
    attributed to these bytes ALONE: without their own evidence (delivery log time, source-index publication) the answer is None (not
    recorded); with it, the latest of the typed time and their own times is used, as before (a later time only delays, never advances)."""
    from v9.delta import source_chrono as SC
    avail = snap.get("available_at") or fallback
    try:
        from v9.delta import srcindex as SI, srcrev as SR
        idx = SI.load(pathlib.Path(desk_root)) or {}
        times = SR.rule_times((((idx.get("documents") or {}).get(snap.get("sha256")) or {}).get("publication")) or [])
    except (OSError, ValueError, KeyError, TypeError, DeltaRefusal):
        times = []
    if earlier and not snap.get("available_at") and not times:              # R03-43 xf1: another document's time is never this revision's
        return None
    for t in times:
        if not avail or SC.cutoff_later(t, avail):
            avail = t
    return avail


def cutoff_relation(available_at, cutoff) -> str:
    """R03-43 xa (IR42-09): how a snapshot's availability relates to a case information cutoff, read as instants (source_chrono), never
    as text: WITHIN_CUTOFF (established at or before it; a bare-date cutoff covers its whole UTC day), AFTER_CUTOFF (established after it),
    NOT_ESTABLISHED_BEFORE (its recorded time overlaps the cutoff: a bare date on an instant cutoff's day, a minute-precision time in the
    cutoff's minute), UNREADABLE (either side is not a date or an instant with an offset)."""
    from v9.delta import source_chrono as SC
    late = SC.may_be_after(str(available_at), str(cutoff))
    if late is None:
        return "UNREADABLE"
    if not late:
        return "WITHIN_CUTOFF"
    return "AFTER_CUTOFF" if SC.after(str(available_at), str(cutoff)) else "NOT_ESTABLISHED_BEFORE"


def revision_kind(available_at, cur_case: dict) -> str:
    """NEW_DISCLOSURE when the availability is not established at or before the case cutoff (it opens a new information set),
    SOURCE_CORRECTION otherwise. Until R03-42 this compared the texts ('…T12:00:00Z' > '2026-10-29'; '…T08:00:01-04:00' < '…T12:00:00Z'),
    so an availability inside a bare-date cutoff's day read as new and one after an instant cutoff written with an offset read as a
    correction. An unreadable time keeps the earlier text comparison (unchanged there)."""
    cut = str(cur_case.get("information_cutoff") or cur_case.get("as_of") or "")
    rel = cutoff_relation(available_at, cut)
    if rel == "UNREADABLE":
        return "NEW_DISCLOSURE" if str(available_at) > cut else "SOURCE_CORRECTION"
    return "SOURCE_CORRECTION" if rel == "WITHIN_CUTOFF" else "NEW_DISCLOSURE"


def observation_problem(fd: dict, case: dict) -> str | None:
    """A balance must describe the date the destination holds: an opening balance observed at another date is another
    period, not a correction (v2 field `observation`; /1 rules carry it as 'POINT <date>' in `period`)."""
    m = re.match(r"^accounts\.(\d+)\.opening\.value$", fd["path"])
    if not m:
        return None
    obs = fd.get("observation") or (fd.get("period") or "").replace("POINT ", "")
    acct = (case.get("accounts") or [{}] * (int(m.group(1)) + 1))[int(m.group(1))]
    have = (acct.get("opening") or {}).get("date")
    if fd.get("measure") not in (None, "POINT_IN_TIME"):
        return f"{fd['path']}: an opening balance is a POINT_IN_TIME value, the rule declares {fd.get('measure')}"
    if obs and have and obs != have:
        return f"{fd['path']}: the source value is observed at {obs}, the case's opening balance is dated {have}: a different period is not a correction"
    return None


_FACTOR = {"unit": 1, "thousand": 1_000, "million": 1_000_000, "billion": 1_000_000_000}


def unit_problem(fd: dict, case: dict) -> str | None:
    """A rule's stated unit × its declared scale must be exactly the case's currency and scale: 3,613,125 (USD thousands) never
    stands for 3,613,125 USD millions, and a CAD trading figure never fills a USD reporting amount (no conversion method)."""
    from v9.delta.xlupdate import _currency_unit
    if any(fd["path"].startswith(p_) for p_ in ("dividends.evidence", "shares.")):
        return None                                                       # per-share / count fields carry their own unit
    ccur, csc = _currency_unit(case.get("unit")); fcur, fsc = _currency_unit(fd.get("unit"))
    if not fcur or not fsc:
        return f"{fd['path']}: the rule states no currency/scale ({fd.get('unit')!r}); a value without unit metadata is not used"
    if ccur and fcur != ccur:
        return f"{fd['path']}: the source states {fcur}, the case reports {ccur}; no conversion method is declared, nothing is converted"
    try:
        sc = T._num(fd.get("scale", "1"), "scale")
    except DeltaRefusal:
        return f"{fd['path']}: scale {fd.get('scale')!r} is not a number"
    from decimal import Decimal as _D
    if csc and sc != _D(_FACTOR[fsc]) / _D(_FACTOR[csc]):                 # value in case units = stated value × scale
        return f"{fd['path']}: {fd.get('unit')!r} × scale {fd.get('scale', '1')} is not the case unit {case.get('unit')!r}; declare the scale explicitly (display formatting is not metadata)"
    return None


UNIT_CODES = ("UNIT_REPEAT_CONFLICT", "UNIT_STATED_DIFFERS")


def unit_context_problem(fd: dict, text: str) -> dict | None:
    """R03-44 ye (XA-INT-UNITREPEAT). The unit statement in force at EVERY occurrence of the declared pattern (the nearest unit statement
    before the captured figure in the same text view: a table caption, a header or a lead-in). Allow-list rule, one for every field:
      - occurrences under two or more different stated units (CAD millions and USD millions, thousands and millions, or a conflicting
        statement) -> UNIT_REPEAT_CONFLICT: the first match is never taken, whatever the values;
      - every stated occurrence under one unit that is not the rule's declared unit (currency or scale) -> UNIT_STATED_DIFFERS.
    An occurrence with no unit statement before it adds no meaning of its own (it is not a conflict). Per-share and count fields carry their
    own unit (as in unit_problem) and are not checked here. None when the occurrences agree with the declaration. Reads only."""
    if any(fd["path"].startswith(p_) for p_ in ("dividends.evidence", "shares.")):
        return None
    from v9.delta import tables as TB
    from v9.delta.xlupdate import _currency_unit
    stmts = TB.unit_statements_at(text); occ = []
    for m in re.finditer(fd["pattern"], text):
        ctx = TB.unit_in_force(stmts, m.start(1))
        occ.append({"value": m.group(1).replace(",", ""), "at": m.start(1), "statement": (ctx or {}).get("text"), "currency": (ctx or {}).get("currency"), "scale": (ctx or {}).get("scale"),
                    "conflict": bool((ctx or {}).get("conflict"))})
    stated = {(o["currency"], o["scale"], o["conflict"]) for o in occ if o["statement"]}
    fcur, fsc = _currency_unit(fd.get("unit")); declared = {"unit": fd.get("unit"), "currency": fcur, "scale": _FACTOR.get(fsc) if fsc else None}
    show = lambda: "; ".join(f'{o["value"]} under {o["statement"]!r}' if o["statement"] else f'{o["value"]} (no unit statement before it)' for o in occ[:6])
    if len(stated) > 1 or any(c for _c, _s, c in stated):
        return {"reason_code": "UNIT_REPEAT_CONFLICT", "unit_contexts": occ[:20], "declared_unit": declared,
                "reason": f"UNIT_REPEAT_CONFLICT: {fd['path']}: the declared pattern matches {len(occ)} figures under different stated units ({show()}); the first match is not "
                          f"taken. Narrow the pattern to the table whose unit is {fd.get('unit')!r}, or declare the other unit; nothing chosen"}
    if len(stated) == 1:
        (cur, sc, _c), = stated
        if (cur and fcur and cur != fcur) or (sc and declared["scale"] and sc != declared["scale"]):
            return {"reason_code": "UNIT_STATED_DIFFERS", "unit_contexts": occ[:20], "declared_unit": declared,
                    "reason": f"UNIT_STATED_DIFFERS: {fd['path']}: the rule declares {fd.get('unit')!r} but the document states {next(o['statement'] for o in occ if o['statement'])!r} "
                              f"where the pattern matches ({show()}); nothing converted or chosen"}
    return None


def _cited_by(desk_root) -> dict:
    st = T.ThesisStore(pathlib.Path(desk_root) / "theses"); out = {}
    for tid in st.ids():
        try:
            c = st.case(st.get(tid)["spec"]["case"]["digest"])
        except DeltaRefusal:
            continue
        for u in {s_.get("url") for s_ in c.get("sources", [])} - {None}:
            out.setdefault(u, []).append(tid)
    return out


def import_reports(desk_root, *, inbox=None, receipts=None, roots=None, limit: int = MAX_BATCH, offline: bool | None = None, fail_after: str | None = None, ledger=None, outcomes=None,
                   hold: bool | None = None) -> dict:
    """receipts: the EXISTING watch_intake receipts directory (never rewritten); outcomes: this adapter's per-report records.
    hold: None = the desk's watch_config 'evidence_change' (PREVIEW_FIRST holds a change to evidence the case already cites; default COMPUTE);
    False = compute (a confirmed preview, or a binding applied from its own preview)."""
    root = pathlib.Path(desk_root); cfg = config(root); inbox = pathlib.Path(inbox or cfg["inbox"]); rdir = pathlib.Path(receipts or cfg["receipts"]); roots = roots or cfg["evidence_roots"]
    odir = pathlib.Path(outcomes or cfg["outcomes"])                   # always the desk's own outcome records unless explicitly given
    offline = (os.environ.get("YUCLAW_OFFLINE") == "1") if offline is None else offline
    hold = (cfg["evidence_change"] == "PREVIEW_FIRST") if hold is None else bool(hold)
    if not 1 <= int(limit) <= MAX_BATCH:
        raise DeltaRefusal("WATCH_LIMIT", f"limit must be 1..{MAX_BATCH}")
    ev = Events(root / "changes"); summary = {"schema": EVENT_SCHEMA + "#import", "started_at": now_ts(), "inbox": str(inbox), "inbox_present": inbox.is_dir(), "reports": [], "counts": {}}
    (root / "changes").mkdir(parents=True, exist_ok=True)
    with open(root / "changes" / ".watch.lock", "a+") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)                                    # overlapping invocations run one after the other
        try:
            files = sorted(inbox.glob("report-*.json"))[: int(limit)] if inbox.is_dir() else []
            rs = rules(root)
            for p in files:
                done = odir / f"{p.name[7:-5]}.json"
                prior = json.loads(done.read_text()) if done.exists() else None
                if prior and prior.get("adapter", {}).get("state") != "FAILED_RETRYABLE":
                    summary["reports"].append({"file": p.name, "state": "ALREADY_PROCESSED", "findings": prior.get("adapter", {}).get("findings", [])}); continue
                if p.is_symlink() or p.stat().st_size > MAX_REPORT_BYTES:
                    summary["reports"].append({"file": p.name, "state": "REFUSED", "reason": "symlink or larger than the bounded report size"}); continue
                rec = WI.process_one(p, rdir, ledger=ledger)              # existing receipt reused (ALREADY_PROCESSED) or written once
                if rec.get("ingested") != "INGESTED":
                    summary["reports"].append({"file": p.name, "state": "REFUSED", "reason": "; ".join(rec.get("problems") or [rec.get("delivered", "")])}); continue
                rep = json.loads(p.read_bytes())
                inert = INERT_DECLARED.get(rep.get("schema"), set())
                ignored = sorted({path for path, k in _keys(rep) if k.lower() in FORBIDDEN_KEYS and path in inert})
                bad = sorted({path for path, k in _keys(rep) if k.lower() in FORBIDDEN_KEYS and path not in inert})
                if bad or len(rep.get("findings", [])) > MAX_FINDINGS:
                    adapter = {"state": "REFUSED", "reason": f"keys that look like commands or authority are not accepted: {bad}" if bad else "too many findings", "findings": []}
                    _write(done, rec, adapter); summary["reports"].append({"file": p.name, **adapter}); continue
                outs = []
                try:
                    for f in rec["findings"]:
                        rf = next(x for x in rep["findings"] if x["id"] == f["id"])
                        f = dict(f, sources=f.get("sources") or WI._normalise(rep)[[x["id"] for x in rep["findings"]].index(f["id"])].get("sources"))
                        o = _finding(root, f, rf, rec["intake_id"], rs, roots, ev, offline=offline, fail_after=fail_after, hold=hold)
                        outs.append(o)
                        for so in o.get("sources") or []:
                            if so.get("event_key") and so["state"] in ("COMPUTED_DRAFT", "NO_FINANCIAL_CHANGE", "NEEDS_INTERPRETATION", "LINKED"):
                                ev.append({"schema": EVENT_SCHEMA, "event_id": f"WE-{len(ev.records()) + 1}", "event_key": so["event_key"], "state": so["state"], "receipt": rec["intake_id"],
                                           "finding_id": o["finding_id"], "rule_id": so.get("rule_id"), "source": so["url"], "snapshot": so.get("snapshot"), "drafts": so.get("drafts"),
                                           "linked_to": so.get("linked_to"), "reported_sha256": so.get("reported_sha256"), "recorded_at": now_ts()})
                    adapter = {"state": "PROCESSED", "findings": outs, "processed_at": now_ts(), "report_schema": rep.get("schema"),
                               "ignored_inert_fields": ignored, "report_status_text": "historical (as of the report's observed_at); never executed or used as instructions"}
                except Exception as exc:                                  # noqa: BLE001 — recorded, retried on the next import
                    adapter = {"state": "FAILED_RETRYABLE", "reason": f"{type(exc).__name__}: {str(exc)[:300]}", "findings": outs, "failed_at": now_ts()}
                _write(done, rec, adapter); summary["reports"].append({"file": p.name, **{k: v for k, v in adapter.items() if k != "processed_at"}})
        finally:
            fcntl.flock(lk, fcntl.LOCK_UN)
    fs = [f for r in summary["reports"] for f in r.get("findings", [])]
    summary["counts"] = {s: sum(1 for f in fs if f["state"] == s) for s in STATES if any(f["state"] == s for f in fs)} | {"reports": len(summary["reports"]), "reports_refused": sum(1 for r in summary["reports"] if r["state"] == "REFUSED"),
                                                                                                                       "reports_failed": sum(1 for r in summary["reports"] if r["state"] == "FAILED_RETRYABLE"), "already_processed": sum(1 for r in summary["reports"] if r["state"] == "ALREADY_PROCESSED")}
    summary["finished_at"] = now_ts()
    log = root / "changes" / "watch_imports.jsonl"
    from v9.delta import jsonl_tail as JT
    with open(root / "changes" / ".watch.lock", "a+") as lk:                 # R0338-IR-08: the run record is appended under the same lock, after a seal
        fcntl.flock(lk, fcntl.LOCK_EX)
        try:
            JT.seal(log)
            with open(log, "a") as fh:
                fh.write(json.dumps({k: summary[k] for k in ("started_at", "finished_at", "inbox", "inbox_present", "counts")}, sort_keys=True) + "\n")
        finally:
            fcntl.flock(lk, fcntl.LOCK_UN)
    return summary


def _write(done, rec, adapter):
    done.parent.mkdir(parents=True, exist_ok=True); body = dict(rec, adapter=adapter); body.pop("this_run", None)
    tmp = done.with_suffix(".tmp"); tmp.write_text(json.dumps(body, indent=1, ensure_ascii=False, default=str)); tmp.replace(done)


def status(desk_root) -> dict:
    root = pathlib.Path(desk_root); cfg = config(root); log = root / "changes" / "watch_imports.jsonl"
    from v9.delta import jsonl_tail as JT
    runs = JT.records(log)                                                       # R0338-IR-02/IR-08
    rd = pathlib.Path(cfg["outcomes"]); recs = [json.loads(p.read_text()) for p in sorted(rd.glob("*.json"))] if rd.is_dir() else []
    inbox = pathlib.Path(cfg["inbox"])
    return {"inbox": cfg["inbox"], "inbox_present": inbox.is_dir(), "reports_on_disk": len(list(inbox.glob("report-*.json"))) if inbox.is_dir() else 0,
            "last_import": runs[-1] if runs else None, "last_successful_import": next((r for r in reversed(runs) if not r["counts"].get("reports_failed")), None),
            "findings": [dict(f, report=p_.get("intake_id")) for p_ in recs for f in (p_.get("adapter") or {}).get("findings", [])],
            "reports": [{"intake_id": p_.get("intake_id"), "state": (p_.get("adapter") or {}).get("state"), "reason": (p_.get("adapter") or {}).get("reason"), "observed_at": p_.get("report_observed_at")} for p_ in recs],
            "events": Events(root / "changes").records()}
