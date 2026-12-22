"""Proposed source revisions and their consequences (V10 R03-16 S2: R16-U01..U05). Draft research only: a proposal never changes
accepted evidence, the real archive, an old record or an owner label, and it is never an approval.

Typed snapshots   logical source, document hash, locator, entity/scope, currency, unit/scale, measure, period/instant, payment bucket,
                  publication (UTC instant with original offset/precision and tz database identity, or a calendar date with its stated
                  zone/calendar), event/effective date, retrieval time and interpretation are SEPARATE fields. Publication is not
                  measurement; an as-of instant is not a maturity bucket; retrieval time is not availability.
Availability      against a research cutoff: a UTC instant compares directly; a date-only publication becomes an interval in its stated
                  zone or calendar; with no zone the interval is widened to every zone (UTC-12..UTC+14), so a same/adjacent-day
                  comparison stays UNKNOWN. No file mtime, host zone or retrieval time is ever used.
Classification    NEW_PERIOD (a separately dated draft), RESTATEMENT (new information at its own publication time), PROVENANCE_ONLY
                  (same financial content, different bytes/locator: arithmetic unchanged, support needs a new check), CONTEXT_CHANGE /
                  CONTEXT_CONFLICT (entity, currency, measure, period, restriction or sign changed: never NO_CHANGE), NO_CHANGE.
Impact            two independent lists: graph-reachable dependents (typed edges only) and a serialized-reference inventory that
                  repeatedly scans every saved record's text for the old snapshot AND every affected/unknown identity until a fixed point.
                  A reference without a graph path is IMPACT_UNKNOWN; an unreadable record is NOT_SCANNABLE; cycles terminate by identity.
Dispositions      (R03-16B-FIX) the union of graph dependents and text-scan hits, by identity-version, gets exactly one of CHILD_CREATED,
                  UNRESOLVED(reason, blocked_by), UNKNOWN_IMPACT, NOT_VERSIONED_BY_DESIGN(next action) or OUT_OF_PROJECT, following the frozen
                  type map (tests/fixtures/r0316fix/REVISION_TYPE_MAP_v1.json); NOT_SCANNABLE lines stay as completeness entries. A DOCUMENT
                  root (exact old bytes -> exact new bytes) re-resolves each context's locator in the new bytes (row label + headers, exactly
                  one cell; never the old position or number); only SOURCE-origin plan items take the new value; assumptions keep theirs
                  with a visible SUPPORTING_CONTEXT_CHANGED warning; saved plan briefs (fbrief) are regenerated from the new plan.
Save              one atomic transaction: PREPARED marker → children tagged with the transaction → COMMITTED marker. Staged children are
                  invisible to normal readers until COMMITTED; recovery resumes the declared transaction or quarantines it. The logical
                  request identity is a canonical digest of the proposed content, target versions, dependency/source digests and the
                  semantic contract (never a session token): a retry after a restart returns the same proposal.
Sensitivity       the existing finite search style: the option space is declared, counted arithmetically, enumerated lexicographically
                  (last axis fastest) up to a cap, and the untested remainder is stored losslessly (cursor + order). No probability,
                  value of information, optimality or ranking."""
from __future__ import annotations

from v9.delta import jsonl_tail as _JT  # R03-38 IR-02: journal lines split on "\n" only (a U+2028 in a note is not a line break)
import copy
import datetime
import itertools
import json
import math
import re
from decimal import Decimal as D

from v9.delta import fplan as F, research as R, workspace as w
from v9.delta.contracts import DeltaRefusal

SCHEMA = "yuclaw.source-revision/1"
SEMANTICS = "yuclaw.source-revision-semantics/2"          # R03-16B-FIX: closed-set dispositions, DOCUMENT roots, value propagation, saved briefs
SEMANTICS_V1 = "yuclaw.source-revision-semantics/1"
TXN_SCHEMA = "yuclaw.revision-transaction/1"
SENS_SCHEMA = "yuclaw.sensitivity/1"
TYPED = ("logical_source", "doc_sha256", "locator", "entity", "currency", "unit_scale", "measure", "period", "payment_bucket", "restriction", "sign_convention", "value", "interpretation")
CONTEXT_FIELDS = ("entity", "currency", "unit_scale", "measure", "period", "payment_bucket", "restriction", "sign_convention")
PROVENANCE_FIELDS = ("doc_sha256", "locator", "logical_source")
MAX_RECORDS, MAX_SENS = 5000, 64
_INSTANT = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:\d{2})?(\.\d+)?(Z|[+-]\d{2}:\d{2})$")
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


# ---------------------------------------------------------------- time
def tzdb_version() -> str:
    try:
        import zoneinfo, importlib.metadata as md
        try:
            return "tzdata " + md.version("tzdata")
        except md.PackageNotFoundError:
            return "system zoneinfo"
    except Exception:                                                     # noqa: BLE001
        return "unknown"


def instant(text: str, tz_db: str | None = None) -> dict:
    """A stored real instant: UTC plus the original text/offset and precision. Never reinterpreted from a zone name later."""
    if not isinstance(text, str) or not _INSTANT.match(text):
        raise DeltaRefusal("SRCREV_TIME", f"{text!r} is not an instant with an explicit offset (e.g. 2027-01-05T21:15:00-05:00 or ...Z)")
    from v9.delta import source_chrono as SC
    t = SC.utc_instant(text)                                              # R03-42 wc (R0342-WC-CHRONO-02): same reading on Python 3.10 and 3.12
    if t is None:
        raise DeltaRefusal("SRCREV_TIME", f"{text!r} is not a real date and time with an explicit offset")
    prec = "SECOND" if text.count(":") >= 3 or (text.count(":") == 2 and "Z" in text and len(text.split("T")[1]) > 6) else "MINUTE"
    return {"utc": t.astimezone(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "original": text, "precision": prec, "tz_db": tz_db or tzdb_version()}


def _interval(pub: dict) -> tuple | None:
    """(earliest UTC, latest UTC) the publication can be, or None when nothing is known."""
    if not pub:
        return None
    if pub.get("utc"):
        t = datetime.datetime.fromisoformat(pub["utc"].replace("Z", "+00:00")); slack = {"SECOND": 0, "MINUTE": 59}.get(pub.get("precision"), 0)
        o_ = pub.get("original")                                          # R0339-WB-INSTANT: "utc" keeps whole seconds; a fraction of a second in the
        if isinstance(o_, str) and _INSTANT.match(o_) and "." in o_:      # original text is part of the instant (23:59:59.5 is after 23:59:59)
            from v9.delta import source_chrono as SC
            t = SC.utc_instant(o_) or t                                   # R03-42 wc: 3.10 read '.5' as an error (fromisoformat accepts 3 or 6 digits there)
        return t, t + datetime.timedelta(seconds=slack)
    d = pub.get("date")
    if not d or not _DATE.match(d):
        return None
    day = datetime.datetime.fromisoformat(d + "T00:00:00+00:00")
    cal = pub.get("calendar") or pub.get("zone")
    if cal in ("UTC", "Etc/UTC", "UTC_END_OF_DAY"):
        return day, day + datetime.timedelta(days=1) - datetime.timedelta(seconds=1)
    if cal:
        from zoneinfo import ZoneInfo
        z = ZoneInfo(cal); lo = datetime.datetime.fromisoformat(d + "T00:00:00").replace(tzinfo=z)
        return lo.astimezone(datetime.timezone.utc), (lo + datetime.timedelta(days=1) - datetime.timedelta(seconds=1)).astimezone(datetime.timezone.utc)
    return day - datetime.timedelta(hours=14), day + datetime.timedelta(days=1, hours=12) - datetime.timedelta(seconds=1)   # every zone


def availability(pub: dict, cutoff: dict) -> dict:
    """AVAILABLE / UNAVAILABLE / UNKNOWN for a research cutoff ({"utc": ...Z} or {"date": ..., "calendar": "UTC_END_OF_DAY"})."""
    iv = _interval(pub)
    end = None                                                            # R0339-WB-INSTANT: a date cutoff covers its whole UTC day (up to, not including, the next midnight)
    if cutoff.get("utc"):
        from v9.delta import source_chrono as SC
        c = SC.utc_instant(cutoff["utc"]) or datetime.datetime.fromisoformat(cutoff["utc"].replace("Z", "+00:00"))
    elif cutoff.get("date") and cutoff.get("calendar") in ("UTC", "UTC_END_OF_DAY"):
        c = datetime.datetime.fromisoformat(cutoff["date"] + "T23:59:59+00:00"); end = c + datetime.timedelta(seconds=1)
    else:
        return {"state": "UNKNOWN", "why": "the cutoff states no instant or common calendar"}
    if iv is None:
        return {"state": "UNKNOWN", "why": "no publication time is stated (retrieval time is not availability)"}
    lo, hi = iv
    if (hi < end) if end else (hi <= c):
        return {"state": "AVAILABLE", "interval": [lo.isoformat(), hi.isoformat()], "cutoff": c.isoformat()}
    if (lo >= end) if end else (lo > c):
        return {"state": "UNAVAILABLE", "interval": [lo.isoformat(), hi.isoformat()], "cutoff": c.isoformat()}
    return {"state": "UNKNOWN", "interval": [lo.isoformat(), hi.isoformat()], "cutoff": c.isoformat(), "why": "the publication interval overlaps the cutoff (zone or clock precision not stated)"}


# ---------------------------------------------------------------- typed snapshots and their diff
def snapshot(**kw) -> dict:
    s = {k: kw.get(k) for k in TYPED}
    s["publication"] = kw.get("publication"); s["event_date"] = kw.get("event_date"); s["retrieval"] = kw.get("retrieval")
    s["field_origins"] = kw.get("field_origins") or {}
    for k in ("period",):
        p = s.get(k) or {}
        for x in ("end", "start"):
            if p.get(x) is not None and not _DATE.match(str(p[x])):
                raise DeltaRefusal("SRCREV_TIME", f"{k}.{x}: measurement dates stay calendar dates (YYYY-MM-DD), never an invented midnight instant")
    return s


def snapshot_of_association(rec: dict) -> dict:
    """A typed snapshot of a saved citation-context association (its own stated request and pinned citation)."""
    b = rec["body"]; req = b.get("request") or {}
    return snapshot(logical_source=(b.get("citation") or {}).get("fact_id"), doc_sha256=(b.get("citation") or {}).get("sha256"), locator={k: (b.get("locator") or {}).get(k) for k in ("table", "row", "col", "row_label")},
                    entity=req.get("entity"), currency=req.get("currency"), unit_scale=(b.get("citation") or {}).get("unit"), measure=req.get("measure"), period=req.get("period"), payment_bucket=req.get("payment_bucket"),
                    value=(b.get("citation") or {}).get("value"), interpretation=b.get("request_origin"), field_origins=b.get("field_origins") or {}, publication=b.get("publication"))


def _num(v):
    try:
        return D(str(v))
    except Exception:                                                     # noqa: BLE001
        return None


def diff(old: dict, new: dict, *, cutoff: dict | None = None, plan_currency: str | None = None) -> dict:
    """Field-by-field status and the revision class. Equal numbers never make a revision a no-op."""
    fields = {}
    for k in TYPED:
        a, b = old.get(k), new.get(k)
        if a is None and b is None:
            st = "NOT_STATED"
        elif a is None or b is None:
            st = "NOT_CHECKED"
        elif k == "value":
            st = "UNCHANGED" if _num(a) is not None and _num(a) == _num(b) else "CHANGED"
        else:
            st = "UNCHANGED" if w.digest(a) == w.digest(b) else "CHANGED"
        fields[k] = {"old": a, "new": b, "state": st}
    conflicts = []
    if plan_currency and new.get("currency") and new["currency"] != plan_currency:
        conflicts.append({"field": "currency", "detail": f"the new snapshot is {new['currency']}; the dependent plan is {plan_currency}: nothing is converted"})
    for k in CONTEXT_FIELDS:
        if fields[k]["state"] == "CHANGED":
            conflicts.append({"field": k, "detail": f"{k} changed: the dependent claim must be rechecked against the new context"})
    ctx_changed = any(fields[k]["state"] in ("CHANGED", "NOT_CHECKED") for k in CONTEXT_FIELDS)
    prov_changed = any(fields[k]["state"] == "CHANGED" for k in PROVENANCE_FIELDS)
    val_changed = fields["value"]["state"] == "CHANGED"
    po, pn = (old.get("period") or {}).get("end"), (new.get("period") or {}).get("end")
    if po and pn and pn > po:
        cls = "NEW_PERIOD"
    elif fields["period"]["state"] == "CHANGED":
        cls = "CONTEXT_CONFLICT"
    elif conflicts:
        cls = "CONTEXT_CONFLICT"
    elif ctx_changed:
        cls = "CONTEXT_CHANGE"
    elif val_changed:
        cls = "RESTATEMENT"
    elif prov_changed:
        cls = "PROVENANCE_ONLY"
    else:
        cls = "NO_CHANGE"
    out = {"fields": fields, "class": cls, "arithmetic": "CHANGED" if val_changed else ("UNCHANGED" if fields["value"]["state"] == "UNCHANGED" else "NOT_CHECKED"),
           "provenance": "CHANGED_REQUIRES_NEW_CHECK" if prov_changed else "UNCHANGED", "context": "CHANGED" if ctx_changed else "UNCHANGED", "conflicts": conflicts,
           "support": "BLOCKED" if conflicts or cls in ("CONTEXT_CONFLICT",) else ("NEEDS_NEW_CHECK" if prov_changed or ctx_changed or val_changed else "UNCHANGED"),
           "rule": "equal displayed numbers never make a revision a no-op; a conflict is never overwritten by a favourable tag"}
    if cls == "NEW_PERIOD":
        out["meaning"] = "a separately dated draft for the new period; the old period's draft and its information cutoff stay as they were"
    elif cls == "RESTATEMENT":
        out["meaning"] = "new information about the old period, available only from its own publication time; earlier research cannot have used it"
    if cutoff:
        out["availability"] = {"old": availability(old.get("publication") or {}, cutoff), "new": availability(new.get("publication") or {}, cutoff)}
    return out


# ---------------------------------------------------------------- impact: graph reachability and an independent serialized inventory
def _graph_edges(rec: dict) -> list:
    """Typed dependencies of one saved record (what it depends on): only declared reference fields, never free text."""
    b = rec.get("body") or {}; out = []
    if rec.get("kind") == "FUNDING_PLAN":
        for x in F._context_items(b):
            if isinstance(x.get("context_ref"), dict) and x["context_ref"].get("id"):
                out.append(x["context_ref"]["id"])
    if rec.get("kind") == "CITATION_CONTEXT":
        if (b.get("binding") or {}).get("id"):
            out.append(b["binding"]["id"])
        if (b.get("citation") or {}).get("sha256"):
            out.append("doc:" + b["citation"]["sha256"])
    if rec.get("kind") == "CONTEXT_BINDING" and (b.get("locator") or {}).get("doc_sha256"):
        out.append("doc:" + b["locator"]["doc_sha256"])
    for dep in (b.get("depends_on") or []):                               # an explicit typed dependency list (fictional fixtures, projections)
        out.append(dep)
    return out


def inventory(records: list, source_tokens: list, *, graph_edges=None, unreadable: list = (), cap: int = MAX_RECORDS) -> dict:
    """records: [{"kind","id","rev","body","text"}] (text = the serialized line). Returns graph dependents (with paths), the
    serialized-reference inventory to a fixed point, impact-unknown, NOT_SCANNABLE, cycles, dangling references and gaps."""
    ge = graph_edges or _graph_edges
    recs = {r["id"]: r for r in records}; capped = len(recs) > cap
    deps = {rid: ge(r) for rid, r in recs.items()}
    rev = {}
    for rid, ds in deps.items():
        for d_ in ds:
            rev.setdefault(d_, set()).add(rid)
    # graph reachability from the source tokens (BFS over reverse typed edges)
    paths, frontier, seen = {}, list(source_tokens), set(source_tokens)
    for s in source_tokens:
        paths[s] = [s]
    while frontier:
        n = frontier.pop(0)
        for m in sorted(rev.get(n, ())):
            if m not in seen:
                seen.add(m); paths[m] = paths[n] + [m]; frontier.append(m)
    graph = {k: v for k, v in paths.items() if k not in source_tokens}
    # independent inventory: repeated text scan for the source tokens and every affected/unknown identity
    tokens = set(source_tokens) | set(graph); unknown, rounds = {}, 0
    while True:
        rounds += 1; added = False
        for rid, r in recs.items():
            if rid in graph or rid in unknown or rid in source_tokens:
                continue
            hits = sorted(t for t in tokens if t and t in (r.get("text") or json.dumps(r.get("body"), sort_keys=True)))
            if hits:
                unknown[rid] = {"kind": r.get("kind"), "rev": r.get("rev"), "references": hits, "why": "serialized reference without the required graph path"}; tokens.add(rid); added = True
        if not added or rounds > len(recs) + 1:
            break
    # cycles and dangling references in the typed graph
    cycles = []
    state = {}

    def visit(n, path):
        if state.get(n) == 1:
            cyc = path[path.index(n):] + [n]
            if sorted(cyc) not in [sorted(c) for c in cycles]:
                cycles.append(cyc)
            return
        if state.get(n) == 2:
            return
        state[n] = 1
        for m in deps.get(n, ()):
            if m in recs:
                visit(m, path + [n])
        state[n] = 2
    for n in sorted(recs):
        visit(n, [])
    dangling = sorted({(rid, d_) for rid, ds in deps.items() for d_ in ds if d_ not in recs and not d_.startswith("doc:") and d_ not in source_tokens})
    ns = [{"id": u.get("id") or u.get("line"), "why": u.get("why", "unreadable or unsupported record")} for u in unreadable]
    gaps = (["NOT_SCANNABLE_RECORDS"] if ns else []) + (["INVENTORY_CAPPED"] if capped else []) + (["DANGLING_REFERENCES"] if dangling else []) + (["IMPACT_UNKNOWN_RECORDS"] if unknown else [])
    return {"graph_dependents": {k: {"path": v, "kind": (recs.get(k) or {}).get("kind"), "rev": (recs.get(k) or {}).get("rev")} for k, v in sorted(graph.items())},
            "impact_unknown": unknown, "not_scannable": ns, "cycles": cycles, "dangling": [list(x) for x in dangling], "rounds": rounds, "capped": capped,
            "unaffected": sorted(k for k in recs if k not in graph and k not in unknown), "completeness_gaps": gaps,
            "all_updated_claim": not gaps, "rule": "a reference without a graph path is IMPACT_UNKNOWN, an unreadable record NOT_SCANNABLE; neither is ever reported as unaffected"}


def store_records(desk) -> tuple:
    """Every saved research record line of this desk (latest and older versions as separate identities), read RAW so malformed
    lines are reported as NOT_SCANNABLE rather than skipped. Identity is the record id (all its versions share it)."""
    p = R.ResearchStore(desk.root).path
    recs, bad = {}, []
    if p.exists():
        for n, line in enumerate(_JT.split(p.read_text(errors="replace")), 1):
            if not line.strip():
                continue
            try:
                r = json.loads(line)
                rid = r["id"]
            except (ValueError, KeyError, TypeError):
                bad.append({"line": n, "why": "unreadable record line"}); continue
            if not isinstance(r.get("body"), dict):
                bad.append({"id": rid, "why": "record body is not readable"}); continue
            cur = recs.get(rid)
            if cur is None or r.get("revision", 0) >= cur.get("rev", 0):
                recs[rid] = {"kind": r.get("kind"), "id": rid, "rev": r.get("revision"), "body": r["body"], "text": (cur or {}).get("text", "") + line}
            else:
                recs[rid]["text"] += line
    return list(recs.values()), bad


# ---------------------------------------------------------------- the proposal (R03-16B-FIX: closed-set dispositions, value propagation, five-boundary transaction)
TYPE_MAP = "yuclaw.source-revision-type-map/1"
DISPOSITIONS = ("CHILD_CREATED", "UNRESOLVED", "UNKNOWN_IMPACT", "NOT_VERSIONED_BY_DESIGN", "OUT_OF_PROJECT")
BOOKKEEPING = ("REVISION_TXN", "SOURCE_REVISION", "FORK_TXN")
NOT_VERSIONED = {"FUNDING_EXPORT": "the export stays bound to its original plan version and bytes; export again from the new plan",
                 "SENSITIVITY": "run the sensitivity again on the new plan", "COMPANY_LINK": "save the company link again from the new plan, holdings or document",
                 "CHECKPOINT": "checkpoints are never rewritten; take a new checkpoint", "PROJECT": "a container: membership is not changed by a revision",
                 "SOURCE_REVISION": "an earlier proposal is history", "REVISION_TXN": "a transaction marker", "FORK_TXN": "a transaction marker"}
NO_RULE = ("FINANCING", "FIN_COMPARISON", "WITNESS", "SUPPORT_PACKET")
CONTAINERS = ("PROJECT", "CHECKPOINT")              # listed, never read or written by a revision: excluded from the request identity like bookkeeping
INTERRUPT_POINTS = ("before_prepared", "before_children", "after:<child key>", "before_commit", "after_commit")


def visible(rec: dict, committed: set) -> bool:
    """Normal readers: a record staged by a revision transaction is visible only once that transaction committed."""
    t = (rec.get("body") or {}).get("revision_txn")
    return not t or t in committed


def committed_txns(desk) -> set:
    st = R.ResearchStore(desk.root); out = set()
    for r in st.records("REVISION_TXN") if hasattr(st, "records") else []:
        if r["body"].get("state") == "COMMITTED":
            out.add(r["body"]["txn"])
    return out


def _deps_digest(desk, ids: list) -> dict:
    st = R.ResearchStore(desk.root); out = {}
    for i in sorted(set(ids)):
        try:
            h = st.history(i)[-1]; out[i] = {"rev": h["revision"], "digest": w.digest(h["body"])}
        except (DeltaRefusal, KeyError, IndexError):
            out[i] = {"rev": None, "digest": None}
    return out


def store_versions(desk) -> tuple:
    """Every visible saved record line as an identity-version (id@rev) read RAW: malformed lines are NOT_SCANNABLE, never skipped."""
    p = R.ResearchStore(desk.root).path; out, bad = [], []
    if p.exists():
        for n, line in enumerate(_JT.split(p.read_text(errors="replace")), 1):
            if not line.strip():
                continue
            try:
                r = json.loads(line); rid = r["id"]
            except (ValueError, KeyError, TypeError):
                bad.append({"line": n, "why": "unreadable record line"}); continue
            if not isinstance(r.get("body"), dict):
                bad.append({"line": n, "id": rid, "why": "record body is not readable"}); continue
            out.append({"kind": r.get("kind"), "id": rid, "rev": r.get("revision"), "body": r["body"], "name": r.get("name")})
    committed = committed_txns(desk); out = [v for v in out if visible(v, committed)]; latest = {}
    for v in out:
        latest[v["id"]] = max(latest.get(v["id"], 0), v["rev"] or 0)
    for v in out:
        v["latest"] = (v["rev"] or 0) == latest[v["id"]]; v["key"] = f'{v["id"]}@{v["rev"]}'
    return out, bad


def typed_refs(v: dict) -> list:
    """What one saved record version depends on, from its declared reference fields only (never free text): ("doc", sha) or ("rec", id, rev|None)."""
    from v9.delta import fbrief as FB
    b = v["body"]; k = v["kind"]; out = []

    def rec(i, r=None):
        if isinstance(i, str) and i:
            out.append(("rec", i, r if isinstance(r, int) else None))
    if k == "CITATION_CONTEXT":
        if (b.get("citation") or {}).get("sha256"):
            out.append(("doc", b["citation"]["sha256"], None))
        rec((b.get("binding") or {}).get("id"), (b.get("binding") or {}).get("rev"))
    elif k == "CONTEXT_BINDING":
        if (b.get("locator") or {}).get("doc_sha256"):
            out.append(("doc", b["locator"]["doc_sha256"], None))
    elif k == "FUNDING_PLAN":
        for x in F._context_items(b):
            if isinstance(x.get("context_ref"), dict):
                rec(x["context_ref"].get("id"), x["context_ref"].get("rev"))
        for a in b.get("actions") or []:                                   # R03-22 (semantics/3): sourced action amounts and evidenced occurrence/date
            for s_ in a.get("amount_sources") or []:
                if isinstance(s_, dict):
                    rec(s_.get("id"), s_.get("rev"))
            for v_ in (a.get("event_support") or {}).values():
                if isinstance(v_, dict) and isinstance(v_.get("ref"), dict):
                    rec(v_["ref"].get("id"), v_["ref"].get("rev"))
            for ev in a.get("chronology") or []:
                if isinstance(ev, dict) and isinstance(ev.get("ref"), dict):
                    rec(ev["ref"].get("id"), ev["ref"].get("rev"))
    elif k == "NOTE" and b.get("schema") == FB.SCHEMA:
        rec((b.get("plan") or {}).get("id"), (b.get("plan") or {}).get("rev"))
        for s in b.get("sources") or []:
            rec((s.get("context") or {}).get("id"), (s.get("context") or {}).get("rev"))
    elif k == "NOTE" and b.get("schema") == "yuclaw.financing-brief-ref/1":
        rec((b.get("comparison") or {}).get("id"), (b.get("comparison") or {}).get("rev"))
    elif k == "NOTE" and b.get("schema") == "yuclaw.plan-financing-terms/1":       # R03-49 wd: saved financing terms pinned to one plan version
        rec((b.get("plan") or {}).get("id"), (b.get("plan") or {}).get("rev"))
    elif k == "FINANCING":
        for t in (b.get("terms") or {}).values():
            ref = t.get("ref") if isinstance(t, dict) else None
            if isinstance(ref, dict):
                rec(ref.get("binding") or ref.get("id"), ref.get("revision") if isinstance(ref.get("revision"), int) else ref.get("rev"))
    elif k in ("FIN_COMPARISON", "WITNESS"):
        for a in b.get("alternatives") or []:
            rec(a.get("id"), a.get("rev"))
        rec((b.get("calendar") or {}).get("id"), (b.get("calendar") or {}).get("rev"))
    elif k == "SUPPORT_PACKET":
        s = b.get("subject") or {}; rec(s.get("binding") or s.get("alternative"), s.get("revision"))
    elif k in ("FUNDING_EXPORT", "SENSITIVITY"):
        rec((b.get("plan") or {}).get("id"), (b.get("plan") or {}).get("revision"))
        for c in (b.get("dependencies") or {}).get("contexts") or []:
            rec(c.get("id"), c.get("rev"))
    elif k == "BRIDGE":                                                     # R03-30 W03: a period bridge depends on the documents of its two pinned cells
        for i_ in b.get("inputs") or []:
            sha_ = str(i_.get("oid") or "").split(":")[0]
            if re.fullmatch(r"[0-9a-f]{64}", sha_):
                out.append(("doc", sha_, None))
    elif k == "COMPANY_LINK":
        c = b.get("condition") or {}; p = c.get("plan") if isinstance(c.get("plan"), dict) else {}
        rec(p.get("id"), p.get("revision") if isinstance(p.get("revision"), int) else p.get("rev"))
        sha_ = (c.get("statement") or {}).get("doc_sha256") if c.get("kind") == "DOCUMENT_STATEMENT" else None   # R03-38 W05: a quoted company statement pins its document
        if isinstance(sha_, str) and re.fullmatch(r"[0-9a-f]{64}", sha_):
            out.append(("doc", sha_, None))
        for s_ in (b.get("snapshots") or {}).values():                     # R03-38 W05: the dated holdings snapshots the link's view was computed from
            if isinstance(s_, dict):
                rec(s_.get("id"), s_.get("rev"))
    elif k == "ETF_HOLDINGS":                                               # R03-38 W05: a holdings snapshot pins the document it was read from
        sha_ = (b.get("source") or {}).get("doc_sha256")
        if isinstance(sha_, str) and re.fullmatch(r"[0-9a-f]{64}", sha_):
            out.append(("doc", sha_, None))
    for dep in b.get("depends_on") or []:                                  # an explicit typed dependency list (fixtures, projections)
        rec(dep)
    return out


def _token_re(tokens) -> re.Pattern | None:
    ts = sorted({t for t in tokens if t}, key=len, reverse=True)
    return re.compile(r"(?<![A-Za-z0-9_-])(?:" + "|".join(re.escape(t) for t in ts) + r")(?![A-Za-z0-9_])") if ts else None


def _match(ref, node) -> bool:
    if ref[0] == "doc" or node[0] == "doc":
        return ref[0] == node[0] == "doc" and ref[1] == node[1]
    return ref[1] == node[1] and (ref[2] is None or node[2] is None or ref[2] == node[2])


def _project_of(v):
    return v["id"] if v["kind"] == "PROJECT" else (v["body"] or {}).get("project")


def _unit_pair(unit):
    """('USD', 1_000_000) from 'USD_million' / 'USD millions' / 'USD'; None when not a plain money unit."""
    m = re.fullmatch(r"(CAD|USD|EUR|GBP)(?:[_ ](thousands?|millions?|billions?))?", (unit or "").strip())
    if not m:
        return None
    return m[1], {"": 1, "thousand": 1000, "thousands": 1000, "million": 1000000, "millions": 1000000, "billion": 1000000000, "billions": 1000000000}[m[2] or ""]


def _locate(doc, row_label, headers) -> list:
    hits = []
    for t in doc["tables"]:
        for r in t.get("rows") or []:
            if (r.get("label") or "").strip() != (row_label or "").strip():
                continue
            for v in r.get("values") or []:
                if (v.get("headers") or []) == (headers or []):
                    hits.append((t["index"], v["row"], v["col"]))
    return hits


def reresolve(desk, ctx: dict, new_sha: str) -> dict:
    """C1 against the EXACT new source bytes: the old locator's row label and column headers must identify exactly one cell in the new
    document (the old table/row/column position is never carried over); value, entity, currency, unit/scale and period are then derived
    from the new bytes by the context proposal. Nothing of the old number is copied."""
    from v9.delta import citectx as CX, ctxbind as CB, tables as TB
    raw = CX._raw(desk, new_sha)
    if raw is None:
        return {"state": "UNRESOLVED", "reason": "NEW_BYTES_UNAVAILABLE", "detail": "the new document is not verifiable in this workspace's source archive"}
    b = ctx["body"]; loc = b.get("locator") or {}
    hits = _locate(TB.extract(raw), loc.get("row_label"), loc.get("headers"))
    if not hits:
        return {"state": "UNRESOLVED", "reason": "LOCATOR_NOT_FOUND", "detail": f"no cell labelled {loc.get('row_label')!r} under {loc.get('headers')} in the new document"}
    if len(hits) > 1:
        return {"state": "UNRESOLVED", "reason": "LOCATOR_AMBIGUOUS", "detail": f"{len(hits)} cells labelled {loc.get('row_label')!r} under {loc.get('headers')}; exactly one is required", "cells": hits[:6]}
    t, r, c = hits[0]; pr = CB.propose(raw, t, r, c)
    old_binding = R.ResearchStore(desk.root).get(b["binding"]["id"], b["binding"]["rev"])["body"]
    choices = {k: v for k, v in (old_binding.get("choices") or {}).items() if (pr["fields"].get(k) or {}).get("state") == "ALTERNATIVES" and str(v) in pr["fields"][k]["values"]}
    binding = CB.draft(pr, choices=choices, assumptions=old_binding.get("assumptions") or {}, entity_map=old_binding.get("entity_map") or {})
    fv = lambda f: (binding["fields"].get(f) or {}).get("value")
    val = (pr.get("value") or {}).get("value"); ccy = fv("currency"); scale = fv("scale")
    unit = (f"{ccy}" + ({"1": "", "1000": "_thousand", "1000000": "_million", "1000000000": "_billion"}.get(str(scale), f"_x{scale}") if scale else "")) if ccy else None
    derived = {"value": val, "value_state": (pr.get("value") or {}).get("state"), "currency": ccy, "scale": scale, "unit": unit, "entity": fv("reporting_entity"), "measure": fv("measure"),
               "period": {"kind": fv("period_kind"), "measurement_date": fv("measurement_date"), "start": fv("duration_start"), "end": fv("duration_end")}, "payment_bucket": fv("payment_bucket"),
               "locator": pr["locator"], "field_origins": {f: (binding["fields"][f].get("origin") or "NOT_STATED") for f in CB.FIELDS}}
    cit = dict(b["citation"], sha256=new_sha, value=val, unit=unit, quote=pr["locator"].get("row_label"))
    body = {k: copy.deepcopy(v) for k, v in b.items() if k not in ("binding", "project", "dependents", "derived_from", "revision_txn")}
    body.update({"citation": cit, "locator": pr["locator"], "proposal_digest": pr["proposal_digest"], "field_origins": derived["field_origins"], "dependents": []})
    check = CB.check(binding, b.get("request") or {}, raw, cite_value=val, cite_unit=unit, quote=cit["quote"])
    return {"state": "RESOLVED", "binding_body": binding, "body": body, "derived": derived, "check_state": check["state"]}


def _ctx_value(newc: dict):
    """(value, (currency, scale)) a revised context supplies, from its own new bytes (DOCUMENT) or its saved citation (ASSOCIATION)."""
    if newc.get("derived"):
        d = newc["derived"]
        return d["value"], ((d["currency"], int(d["scale"])) if d.get("currency") and d.get("scale") else None)
    cit = (newc.get("record") or {}).get("body", {}).get("citation") or {}
    return cit.get("value"), _unit_pair(cit.get("unit"))


def _old_ctx_value(st, key):
    i, r = key.split("@")
    try:
        return (st.get(i, int(r))["body"].get("citation") or {}).get("value")
    except (DeltaRefusal, ValueError):
        return None


AMOUNT_FIELD = lambda x: "gross" if "gross" in x and "amount" not in x else "amount"


def _derive_bridge(desk, v, old_sha, new_sha) -> dict:
    """R03-30 W03 b: a BRIDGE pinned to the old bytes, re-read in the new bytes. Each operand on the old document is located again by its row
    label and column headers (exactly one cell; never the old position or number), read with the researcher's labels, and the bridge engine
    recomputes the result. Operands on other documents are kept. A refused computation leaves the bridge UNRESOLVED."""
    from v9.delta import bridges as B, citectx as CX, rproject as P, tables as TB
    raw = CX._raw(desk, new_sha)
    if raw is None:
        return {"state": "UNRESOLVED", "reason": "NEW_BYTES_UNAVAILABLE", "detail": "the new document is not verifiable in this workspace's source archive"}
    doc = TB.extract(raw); b = v["body"]; ins = []; changes = []
    for i_ in b["inputs"]:
        if str(i_["oid"]).split(":")[0] != old_sha:
            ins.append(copy.deepcopy(i_)); continue
        ob = i_["observation"]; src = ob.get("source") or {}
        hits = _locate(doc, src.get("label"), src.get("headers"))
        if len(hits) != 1:
            return {"state": "UNRESOLVED", "reason": "LOCATOR_NOT_FOUND" if not hits else "LOCATOR_AMBIGUOUS", "detail": f"{len(hits)} cells labelled {src.get('label')!r} under {src.get('headers')} in the new document; exactly one is required"}
        t, r, c = hits[0]; noid = P.oid(new_sha, t, r, c)
        got = P.observe(desk, noid, {k_: ob.get(k_) for k_ in ("entity", "metric", "basis", "measure", "currency") if ob.get(k_)})
        if got["state"] != "OK":
            return {"state": "UNRESOLVED", "reason": got["state"], "detail": "the located cell cannot be read"}
        ins.append({"oid": noid, "observation": got["observation"], "url": got.get("url"), "published_at": got.get("published_at"), "retrieved_at": got.get("retrieved_at"), "availability_basis": got.get("availability_basis")})
        changes.append({"operand": i_["oid"], "new_operand": noid, "old": ob.get("value"), "new": got["observation"].get("value")})
    res = B.compute(b["op"], ins[0]["observation"], ins[1]["observation"], recon={"action": "EXPLAIN_CONVENTION", "spec": {"kind": "RESTATEMENT"}} if b.get("recon") else None)
    if res["state"] not in ("DERIVED", "BALANCE_COMPARISON"):
        return {"state": "UNRESOLVED", "reason": "BRIDGE_REFUSED", "detail": f"the bridge engine refuses the revised inputs: {res.get('reason')}"}
    body = {k_: copy.deepcopy(x_) for k_, x_ in b.items() if k_ not in ("revision_txn", "derived_from")}
    body.update({"inputs": ins, "result": res})
    return {"state": "RESOLVED", "body": body, "changes": changes, "old": {"value": (b["result"].get("result") or {}).get("value"), "equation": b["result"].get("equation")}, "new": {"value": res["result"]["value"], "equation": res.get("equation")}}


def question_dependents(desk, part_keys: dict, children: list, *, unreadable_ok=True) -> dict:
    """R03-30 W03 a: authored questions (thesis journal) that use a bridge of this revision as a derived amount. Typed dependency = a receipt's
    derived.bridge {id, revision}; a draft that only MENTIONS the bridge id in its text is listed as a mention (impact unknown); an unreadable
    journal line is NOT_SCANNABLE. Questions are NOT written by the revision transaction: each is carried forward by a separate, explicit
    question revision (preview, then save a new version). The preview result with the revised bridge is computed here in memory only."""
    from v9.delta import thesis as T, thesis_view as TV
    st = TV.store_for(desk); typed, mention, bad = [], [], []
    bridges = {k: v for k, v in part_keys.items()}
    child_of = {f'{c["predecessor"]["id"]}@{c["predecessor"]["rev"]}': c for c in children if c["kind"] == "BRIDGE"}
    from v9.delta import history_presence as HP
    HP.check_thesis(st.path, None)                  # R03-41 (IR41-S1-05): a lost thesis journal, or an older copy put back, is not 'no dependent questions'
    p = st.path; lines = _JT.split(p.read_text(errors="replace")) if p.exists() else []
    latest = {}
    for n, line in enumerate(lines, 1):
        if not line.strip():
            continue
        try:
            r_ = json.loads(line); tid = r_["thesis_id"]; ver = int(r_["version"]); sp = r_["spec"]
        except (ValueError, KeyError, TypeError):
            bad.append({"line": n, "why": "unreadable question journal line"}); continue
        latest[tid] = max(latest.get(tid, 0), ver)
        refs = [(cp_, r2) for cp_ in sp.get("checkpoints") or [] for r2 in cp_.get("receipts") or [] if isinstance(r2.get("derived"), dict)]
        hit = [(cp_, r2) for cp_, r2 in refs if f'{(r2["derived"].get("bridge") or {}).get("id")}@{(r2["derived"].get("bridge") or {}).get("revision")}' in bridges]
        if hit:
            for cp_, r2 in hit:
                bk = f'{r2["derived"]["bridge"]["id"]}@{r2["derived"]["bridge"]["revision"]}'
                typed.append({"thesis_id": tid, "version": ver, "receipt": r2["id"], "bridge": bk, "path": list(bridges[bk]) + [f"{tid}@{ver}", f"brief:/thesis/brief?tid={tid}&v={ver} (generated from the question, not stored)"],
                              "_spec": sp, "_cp": cp_, "_r": r2})
        elif any(b_.split("@")[0] in line for b_ in bridges):
            mention.append({"thesis_id": tid, "version": ver, "references": sorted({b_.split("@")[0] for b_ in bridges if b_.split("@")[0] in line}), "why": "mentions a bridge id without a typed derived-input reference"})
    out = []
    for t_ in typed:
        c = child_of.get(t_["bridge"]); row = {k: t_[k] for k in ("thesis_id", "version", "receipt", "bridge", "path")}
        row["latest_version"] = t_["version"] == latest.get(t_["thesis_id"])
        row["disposition"] = "FOLLOW_UP_QUESTION_VERSION" if c else "UNRESOLVED_BRIDGE_NOT_REVISED"
        row["not_in_transaction"] = "the question journal is outside this transaction; a new question version is a separate explicit save"
        try:
            case = st.case(t_["_spec"]["case"]["digest"]); a = T.engine_assumptions(t_["_spec"]); ev = T.evaluate(t_["_spec"], case, a)
            d0 = next((c_["dated"] for c_ in ev.get("checkpoints") or [] if c_.get("dated")), {})
            row["saved_result"] = {k: d0.get(k) for k in ("state", "paid_at_due", "unpaid_at_due")} | {"amount": t_["_r"].get("amount")}
            if c:
                nsp = copy.deepcopy(t_["_spec"]); nr = next(x for cp_ in nsp["checkpoints"] for x in cp_.get("receipts") or [] if x["id"] == t_["receipt"])
                res = c["body"]["result"]; nr["amount"] = res["result"]["value"]; nr["derived"] = dict(nr["derived"], bridge={"id": "(child of " + t_["bridge"] + ")", "revision": 1}, result={k: res["result"].get(k) for k in ("value", "scale", "currency", "unit", "entity", "metric", "measure", "period", "digest")}, equation=res.get("equation"),
                                                                                        operands=[{"role": o_.get("role"), **{k: i_.get(k) for k in ("oid", "observation", "url", "published_at", "retrieved_at", "availability_basis")}} for o_, i_ in zip(nr["derived"]["operands"], c["body"]["inputs"])])
                ev2 = T.evaluate(nsp, case, T.engine_assumptions(nsp)); d1 = next((c_["dated"] for c_ in ev2.get("checkpoints") or [] if c_.get("dated")), {})
                row["preview_result"] = {k: d1.get(k) for k in ("state", "paid_at_due", "unpaid_at_due")} | {"amount": res["result"]["value"]}
        except (DeltaRefusal, KeyError, StopIteration) as exc:
            row["preview_result"] = {"state": "NOT_COMPUTED", "why": str(exc)[:200]}
        out.append(row)
    return {"typed": out, "mentions": mention, "not_scannable": bad,
            "rule": "typed = a derived-input reference to a revised bridge; a mention without that reference is IMPACT_UNKNOWN; an unreadable line is NOT_SCANNABLE; nothing here writes a question"}


def _derive_plan(desk, v, new_of, unresolved, root_key):
    """A new plan body (references rewritten only here) or (None, reason, blocked_by)."""
    st = R.ResearchStore(desk.root); body = copy.deepcopy(v["body"]); ccy_scale = F.money_unit(body["money_unit"]); blocked, cited, changes = [], [], []
    for x in F._context_items(body):
        cr = x.get("context_ref")
        if not isinstance(cr, dict):
            continue
        k = f'{cr.get("id")}@{cr.get("rev")}'
        if k in unresolved:
            blocked.append(k); continue
        if k not in new_of:
            continue
        cited.append(k); newc = new_of[k]; val, up = _ctx_value(newc); item = x.get("id") or x.get("key")
        x["context_ref"] = {"id": newc["id"], "rev": newc["rev"], "recorded_state": newc.get("check_state")}
        old_val = _old_ctx_value(st, k)
        if x.get("origin") == "SOURCE":
            if val is None:
                return None, ("NEW_CONTEXT_HAS_NO_VALUE", f"{item}: the revised context states no value"), [k]
            if up != ccy_scale:
                return None, ("CONTEXT_UNIT_OR_CURRENCY_CONFLICT", f"{item}: the revised context is {up}, the plan is {ccy_scale}; nothing is converted"), [k]
            fld = AMOUNT_FIELD(x); before = x.get(fld); x[fld] = str(val); x["ref"] = {"id": newc["id"], "rev": newc["rev"], "field": "citation.value"}
            changes.append({"item": item, "field": fld, "origin": "SOURCE", "old": before, "new": str(val), "from_context": k, "to_context": {"id": newc["id"], "rev": newc["rev"]}})
        else:
            x["context_warning"] = {"code": "SUPPORTING_CONTEXT_CHANGED", "from": k, "to": {"id": newc["id"], "rev": newc["rev"]}, "old_value": old_val, "new_value": val, "kept_value": x.get(AMOUNT_FIELD(x)), "origin": x.get("origin") or "NOT_STATED",
                                  "note": "an assumption keeps its value; the changed supporting context is shown, it never becomes a source fact"}
            changes.append({"item": item, "field": AMOUNT_FIELD(x), "origin": x.get("origin") or "NOT_STATED", "old": x.get(AMOUNT_FIELD(x)), "new": x.get(AMOUNT_FIELD(x)), "warning": "SUPPORTING_CONTEXT_CHANGED"})
    acted = []                                                                  # R03-22 W01: every sourced action amount this revision changes, applied together
    for a in body.get("actions") or []:
        for s_ in a.get("amount_sources") or []:
            k = f'{s_.get("id")}@{s_.get("rev")}'
            if k in unresolved:
                blocked.append(k); continue
            if k not in new_of:
                continue
            cited.append(k); newc = new_of[k]; val, up = _ctx_value(newc); tgt = s_["target"]; item = f'{a["id"]}:{tgt}'
            if val is None:
                return None, ("NEW_CONTEXT_HAS_NO_VALUE", f"{item}: the revised context states no value"), [k]
            if up != ccy_scale:
                return None, ("CONTEXT_UNIT_OR_CURRENCY_CONFLICT", f"{item}: the revised context is {up}, the plan is {ccy_scale}; nothing is converted"), [k]
            before = a.get(tgt); a[tgt] = str(val); s_.update({"id": newc["id"], "rev": newc["rev"], "recorded_state": newc.get("check_state")})
            acted.append(a["id"])
            changes.append({"item": item, "field": tgt, "origin": "SOURCE", "old": before, "new": str(val), "from_context": k, "to_context": {"id": newc["id"], "rev": newc["rev"]}, "support": F.event_support(a)["labels"]})
        for part, v_ in (a.get("event_support") or {}).items():                  # an evidenced occurrence/date follows its association to the new version
            r_ = v_.get("ref") if isinstance(v_, dict) else None
            if isinstance(r_, dict) and f'{r_.get("id")}@{r_.get("rev")}' in unresolved:
                blocked.append(f'{r_.get("id")}@{r_.get("rev")}')
            elif isinstance(r_, dict) and f'{r_.get("id")}@{r_.get("rev")}' in new_of:
                k = f'{r_.get("id")}@{r_.get("rev")}'; cited.append(k); v_["ref"] = {"id": new_of[k]["id"], "rev": new_of[k]["rev"]}; v_["recorded_state"] = new_of[k].get("check_state")
    if blocked:
        return None, ("BLOCKED_BY_UNRESOLVED_CONTEXT", "a context this plan cites could not be revised"), blocked
    if acted:                                                                   # the whole proposed child is validated once; nothing is clipped or rebalanced
        bad = _revised_plan_problem(v["body"], body, set(acted))
        if bad:
            return None, bad, sorted(set(cited))
    if not cited:
        return None, ("NO_TYPED_DERIVATION", "this plan is reached only through a reference that carries no value"), []
    body.pop("revision_txn", None); body["derived_from"] = {"source_revision": {"key": v["key"]}, "plan": {"id": v["id"], "revision": v["rev"]}, "contexts": [{"old": k, "new": {"id": new_of[k]["id"], "rev": new_of[k]["rev"]}} for k in cited], "changes": changes}
    body["label"] = (v["body"].get("label") or v.get("name") or v["id"]) + " — revised source (draft)"
    return body, changes, None


def _revised_plan_problem(old_body, new_body, acted: set):
    """(reason, detail) when a proposed child whose sourced action amounts were revised is not a valid plan, or None.
    Refused: a validation refusal (e.g. a stated mixed total no longer equal to its parts), an INVALID run (capacity,
    over-repayment, over-retirement) or a settlement of a revised action newly BLOCKED (fractional share without a rounding
    policy, partial settlement without permission)."""
    try:
        F.validate(F.plan_body({"body": new_body}))
    except DeltaRefusal as exc:
        code = "MIXED_SPLIT_INCONSISTENT" if "MIXED_SPLIT_INCONSISTENT" in str(exc) else exc.code
        return ("REVISED_AMOUNT_" + code, str(exc))
    new = F.run(F.plan_body({"body": new_body})); old = F.run(F.plan_body({"body": old_body}))
    if new["state"] == "INVALID":
        p = new["problems"][0]
        return ("REVISED_AMOUNT_" + p["code"], f'{p.get("action")}: {p.get("detail")}; no revised draft is created and the original plan is unchanged')
    old_b = {(b.get("action"), b.get("code")) for b in old.get("blocked") or []}
    nb = [b for b in new.get("blocked") or [] if b.get("action") in acted and (b.get("action"), b.get("code")) not in old_b]
    if nb:
        return ("REVISED_AMOUNT_" + nb[0]["code"], f'{nb[0]["action"]}: {nb[0].get("detail")}; no revised draft is created (nothing is rounded or rebalanced)')
    return None


def _states_for(desk, body, new_of_by_ref):
    """Context states of a derived plan: a revised (not yet saved) context carries its own check state."""
    from v9.delta import citectx as CX
    out = []; plain = copy.deepcopy(body)
    for x in F._context_items(plain):
        cr = x.get("context_ref")
        if isinstance(cr, dict) and isinstance(cr.get("id"), str) and cr["id"].startswith("@child:"):
            st_ = new_of_by_ref.get(cr["id"], {}).get("check_state") or "NOT_CHECKED"
            out.append({"item": x.get("id") or x.get("key"), "ref": cr, "state": st_, "current": st_}); x.pop("context_ref")
    for a in plain.get("actions") or []:                                         # R03-22: revised (unsaved) amount sources / event evidence
        keep = []
        for s_ in a.get("amount_sources") or []:
            if isinstance(s_.get("id"), str) and s_["id"].startswith("@child:"):
                st_ = new_of_by_ref.get(s_["id"], {}).get("check_state") or "NOT_CHECKED"; out.append({"item": f'{a["id"]}:{s_["target"]}', "ref": s_, "state": st_, "current": st_})
            else:
                keep.append(s_)
        if a.get("amount_sources") is not None:
            a["amount_sources"] = keep
        for part, v_ in list((a.get("event_support") or {}).items()):
            r_ = v_.get("ref") if isinstance(v_, dict) else None
            if isinstance(r_, dict) and isinstance(r_.get("id"), str) and r_["id"].startswith("@child:"):
                st_ = new_of_by_ref.get(r_["id"], {}).get("check_state") or "NOT_CHECKED"; out.append({"item": f'{a["id"]}:{part}', "ref": r_, "state": st_, "current": st_}); a["event_support"][part] = {"basis": "ASSUMED"}
    return out + CX.plan_context_states(desk, plain)


def _summ(res):
    s0 = res["scenarios"][0]["outcomes"] if res.get("scenarios") else {}
    return {"claim": res["claim"]["state"], "states": res.get("obligation_states"), "end_cash": s0.get("end_cash"), "paid": {o["id"]: o.get("paid") for o in s0.get("obligations") or []},
            "unpaid": {o["id"]: o.get("unpaid") for o in s0.get("obligations") or []}, "result_digest": res["result_digest"]}


def _partition(desk, root: dict, project, cutoff, cap: int = MAX_RECORDS) -> dict:
    from v9.delta import citectx as CX, fbrief as FB
    st = R.ResearchStore(desk.root); vers, bad = store_versions(desk); capped = len(vers) > cap
    excluded_ids = set(root.get("exclude_ids") or ()); node0 = root["node"]
    cand = [v for v in vers if v["id"] not in excluded_ids]
    refs = {v["key"]: typed_refs(v) for v in cand}; by = {v["key"]: v for v in cand}
    # 1. graph reachability over typed references (identity-versions), with paths
    graph, frontier = {}, [(node0, [root["label"]])]
    while frontier:
        node, path = frontier.pop(0)
        for v in cand:
            if v["key"] in graph:
                continue
            if any(_match(r, node) for r in refs[v["key"]]):
                graph[v["key"]] = path + [v["key"]]; frontier.append((("rec", v["id"], v["rev"]), graph[v["key"]]))
    # 2. independent serialized-reference inventory over ALL candidate versions (body text), repeated to a fixed point
    tokens = {root["text_token"]} | {by[k]["id"] for k in graph}; text, rounds = {}, 0
    while True:
        rounds += 1; added = False; rx = _token_re(tokens)
        for v in cand:
            if v["key"] in text or rx is None:
                continue
            hits = sorted(set(rx.findall(json.dumps(v["body"], sort_keys=True))) - {v["id"]})
            if hits:
                text[v["key"]] = hits; added = True
                if v["id"] not in tokens:
                    tokens.add(v["id"])
        if not added or rounds > len(cand) + 1:
            break
    union = sorted(set(graph) | set(text), key=lambda k: (k.split("@")[0], int(k.split("@")[1] or 0)))
    # 3. one disposition per member
    disp, children, new_of, unresolved = {}, [], dict(root.get("new_of") or {}), {}
    order = {"CITATION_CONTEXT": 0, "CONTEXT_BINDING": 1, "FUNDING_PLAN": 2, "NOTE": 3}
    def put(k, cls, **kw):
        assert k not in disp, k; disp[k] = {"key": k, "kind": by[k]["kind"], "disposition": cls, **kw}
    for k in sorted(union, key=lambda k: (order.get(by[k]["kind"], 9), len(graph.get(k, [])) or 99, k)):
        v = by[k]; kind = v["kind"]; how = "GRAPH" if k in graph else "TEXT_ONLY"
        if kind in BOOKKEEPING or ((v["body"].get("derived_from") or {}).get("source_revision")):
            put(k, "NOT_VERSIONED_BY_DESIGN", reason="EARLIER_REVISION_RECORD", next=NOT_VERSIONED.get(kind, "an earlier revision's output stays as it is"), found_by=how, bookkeeping=True); continue
        if project is not None and _project_of(v) not in (None, project):
            put(k, "OUT_OF_PROJECT", project=_project_of(v), note="listed, never written", found_by=how); continue
        if not v["latest"]:
            put(k, "NOT_VERSIONED_BY_DESIGN", reason="SUPERSEDED_VERSION", next="a later version of this record exists; it carries this revision if it still cites the source", found_by=how); continue
        if how == "TEXT_ONLY":
            if kind in NOT_VERSIONED:
                put(k, "NOT_VERSIONED_BY_DESIGN", reason=kind, next=NOT_VERSIONED[kind], found_by=how, **({"container": True} if kind in CONTAINERS else {}))
            else:
                put(k, "UNKNOWN_IMPACT", references=text[k], why="serialized reference without the required graph path", found_by=how)
            continue
        up = graph[k][-2] if len(graph[k]) >= 2 else root["label"]
        if kind in NOT_VERSIONED:
            put(k, "NOT_VERSIONED_BY_DESIGN", reason=kind, next=NOT_VERSIONED[kind], predecessor_retained=True, found_by=how, path=graph[k], **({"container": True} if kind in CONTAINERS else {})); continue
        if kind == "CITATION_CONTEXT":
            direct = root["mode"] == "DOCUMENT" and (v["body"].get("citation") or {}).get("sha256") == root["old_sha"]
            if not direct:
                put(k, "UNRESOLVED", reason="NO_TYPED_DERIVATION", detail="no field of this context takes a value from the revised node; re-resolve its own pinned document", blocked_by=[up], path=graph[k]); unresolved[k] = True; continue
            rr = reresolve(desk, v, root["new_sha"])
            if rr["state"] != "RESOLVED":
                put(k, "UNRESOLVED", reason=rr["reason"], detail=rr["detail"], blocked_by=[root["label"]], path=graph[k]); unresolved[k] = True; continue
            ph = f"@child:{k}"; new_of[k] = {"id": ph, "rev": 1, "derived": rr["derived"], "check_state": rr["check_state"]}
            children.append({"key": k, "kind": "CITATION_CONTEXT", "label": "context", "body": rr["body"], "binding_body": rr["binding_body"], "derived": rr["derived"], "check_state": rr["check_state"], "predecessor": {"id": v["id"], "rev": v["rev"]},
                             "binding_predecessor": {"id": v["body"]["binding"]["id"], "rev": v["body"]["binding"]["rev"]}})
            put(k, "CHILD_CREATED", child=ph, derived=rr["derived"], check_state=rr["check_state"], path=graph[k]); continue
        if kind == "CONTEXT_BINDING":
            owner = next((m for m in union if by[m]["kind"] == "CITATION_CONTEXT" and (by[m]["body"].get("binding") or {}).get("id") == v["id"] and (by[m]["body"].get("binding") or {}).get("rev") == v["rev"]), None)
            if owner is None:
                put(k, "UNRESOLVED", reason="STANDALONE_BINDING_NOT_REVISED", detail="no affected context owns this binding; propose a binding on the new document", blocked_by=[up], path=graph[k]); unresolved[k] = True
            elif owner in new_of:
                put(k, "CHILD_CREATED", child=f"@child:{owner}#binding", component_of=owner, path=graph[k])
            else:
                put(k, "UNRESOLVED", reason="BLOCKED_BY_UNRESOLVED_CONTEXT", blocked_by=[owner], path=graph[k]); unresolved[k] = True
            continue
        if kind == "FUNDING_PLAN":
            body, changes, blocked = _derive_plan(desk, v, new_of, unresolved, root["label"])
            if body is None:
                put(k, "UNRESOLVED", reason=changes[0], detail=changes[1], blocked_by=blocked or [up], path=graph[k]); unresolved[k] = True; continue
            ph = f"@child:{k}"; new_of[k] = {"id": ph, "rev": 1}
            old_res = F.run(F.plan_body({"body": v["body"]}), context_states=CX.plan_context_states(desk, v["body"]))
            nb = F.plan_body({"body": body}); new_res = F.run(nb, context_states=_states_for(desk, nb, {n["id"]: n for n in new_of.values()}))
            children.append({"key": k, "kind": "FUNDING_PLAN", "label": "plan", "body": body, "predecessor": {"id": v["id"], "rev": v["rev"]}, "changes": changes, "old": _summ(old_res), "new": _summ(new_res)})
            put(k, "CHILD_CREATED", child=ph, changes=changes, old=_summ(old_res), new=_summ(new_res), path=graph[k]); continue
        if kind == "NOTE" and v["body"].get("schema") == FB.SCHEMA:
            pk = f'{v["body"]["plan"]["id"]}@{v["body"]["plan"]["rev"]}'
            if pk in new_of:
                ph = f"@child:{k}"; new_of[k] = {"id": ph, "rev": 1}
                children.append({"key": k, "kind": "NOTE", "label": "brief", "plan_child": pk, "predecessor": {"id": v["id"], "rev": v["rev"]}})
                put(k, "CHILD_CREATED", child=ph, regenerated_from=f"@child:{pk}", path=graph[k])
            else:
                put(k, "UNRESOLVED", reason="BLOCKED_BY_UNRESOLVED_PLAN" if pk in unresolved else "NO_TYPED_DERIVATION", blocked_by=[pk if pk in unresolved else up], path=graph[k]); unresolved[k] = True
            continue
        if kind == "ETF_HOLDINGS":                                              # R03-38 W05: holdings are never re-derived from a revised document
            put(k, "UNRESOLVED", reason="HOLDINGS_RELOAD_REQUIRED", detail="a dated holdings snapshot read from the revised document must be loaded again from the new document and its positions typed again; nothing is carried over", blocked_by=[up], path=graph[k]); unresolved[k] = True; continue
        if kind == "BRIDGE" and root["mode"] == "DOCUMENT":                     # R03-30 W03: re-read the pinned cells in the new bytes and recompute
            rb = _derive_bridge(desk, v, root["old_sha"], root["new_sha"])
            if rb["state"] != "RESOLVED":
                put(k, "UNRESOLVED", reason=rb["reason"], detail=rb["detail"], blocked_by=[root["label"]], path=graph[k]); unresolved[k] = True; continue
            ph = f"@child:{k}"; new_of[k] = {"id": ph, "rev": 1}
            children.append({"key": k, "kind": "BRIDGE", "label": "bridge", "body": rb["body"], "predecessor": {"id": v["id"], "rev": v["rev"]}, "changes": rb["changes"], "old": rb["old"], "new": rb["new"]})
            put(k, "CHILD_CREATED", child=ph, changes=rb["changes"], old=rb["old"], new=rb["new"], path=graph[k]); continue
        put(k, "UNRESOLVED", reason="NO_DERIVATION_RULE", detail=f"a {kind.lower().replace('_', ' ')} is not regenerated by a source revision; recheck it by hand", blocked_by=[up], path=graph[k]); unresolved[k] = True
    # completeness entries (they stay in the denominator)
    ids = {v["id"] for v in vers}; dangling = sorted({(k, r[1]) for k, rs in refs.items() for r in rs if r[0] == "rec" and r[1] not in ids})
    counts = {c: sum(1 for d in disp.values() if d["disposition"] == c) for c in DISPOSITIONS}
    gaps = (["NOT_SCANNABLE_RECORDS"] if bad else []) + (["INVENTORY_CAPPED"] if capped else []) + (["DANGLING_REFERENCES"] if dangling else [])
    complete = not gaps and counts["UNRESOLVED"] == 0 and counts["UNKNOWN_IMPACT"] == 0
    manifest = {"raw_graph_hits": len(graph), "raw_text_hits": sum(len(h) for h in text.values()), "text_hit_records": len(text), "graph_and_text": len(set(graph) & set(text)), "text_only": len(set(text) - set(graph)),
                "union": len(union), "dispositions": counts, "disposition_total": sum(counts.values()), "partition_closed": sum(counts.values()) == len(union) and set(disp) == set(union),
                "not_scannable": [{"line": b_.get("line"), "id": b_.get("id"), "why": b_["why"]} for b_ in bad], "completeness_gaps": gaps, "dangling": [list(x) for x in dangling], "capped": capped, "scan_rounds": rounds,
                "completeness": "COMPLETE" if complete else "PARTIAL", "partial_set": None if complete else {"children": [c["key"] for c in children], "unresolved": sorted(k for k, d in disp.items() if d["disposition"] == "UNRESOLVED"),
                                                                                                          "unknown_impact": sorted(k for k, d in disp.items() if d["disposition"] == "UNKNOWN_IMPACT"), "not_scannable": len(bad)}}
    for c in children:
        c["parent"] = {"id": c["predecessor"]["id"], "revision": c["predecessor"]["rev"]}
    missing = [k for k in union if k not in disp]
    if missing:                                                               # fail closed and say so: every member needs exactly one outcome
        raise DeltaRefusal("SRCREV_PARTITION_NOT_CLOSED", f"no disposition for {missing[:6]}; nothing was previewed or written")
    return {"partition": [disp[k] for k in union], "children": children, "manifest": manifest, "graph": graph, "text": text, "new_of": new_of}


def _canon(o):
    """A child's canonical content for the request identity (placeholders, no transaction tags)."""
    return json.loads(json.dumps(o, sort_keys=True, default=str))


def _finish(desk, root, part, project, cutoff, extra):
    members = [d["key"] for d in part["partition"] if not d.get("bookkeeping") and not d.get("container")]
    dep_ids = sorted({k.split("@")[0] for k in members} | set(root.get("dep_ids") or ()))
    deps = _deps_digest(desk, dep_ids)
    if root["mode"] == "DOCUMENT":
        from v9.delta import citectx as CX
        deps["doc:" + root["old_sha"]] = {"verified": CX._raw(desk, root["old_sha"]) is not None}; deps["doc:" + root["new_sha"]] = {"verified": CX._raw(desk, root["new_sha"]) is not None}
    content = {"root": root["describe"], "project": project, "cutoff": cutoff,
               "partition": [{k: d.get(k) for k in ("key", "disposition", "reason", "blocked_by", "child")} for d in part["partition"] if not d.get("bookkeeping") and not d.get("container")],
               "children": [_canon({k: c.get(k) for k in ("key", "kind", "body", "binding_body", "plan_child", "predecessor", "binding_predecessor")}) for c in part["children"]]}
    ident = w.digest({"content": content, "targets": members, "dependencies": deps, "semantics": SEMANTICS, "fplan": F.SEMANTICS, "type_map": TYPE_MAP})
    unresolved = [{"id": d["key"].split("@")[0], "key": d["key"], "disposition": d["disposition"], "why": d.get("reason") or d.get("why")} for d in part["partition"] if d["disposition"] in ("UNRESOLVED", "UNKNOWN_IMPACT")] + \
                 [{"id": b_.get("id") or f'line {b_.get("line")}', "disposition": "NOT_SCANNABLE", "why": b_["why"]} for b_ in part["manifest"]["not_scannable"]]
    rows = [{"plan": {"id": c["predecessor"]["id"], "revision": c["predecessor"]["rev"]}, "old": c["old"], "new": c["new"], "status": "RECALCULATED"} for c in part["children"] if c["kind"] == "FUNDING_PLAN"]
    out = {"schema": SCHEMA, "semantics": SEMANTICS, "type_map": TYPE_MAP, "root": root["describe"], "project": project, "content": dict(extra.get("content") or {}, root=root["describe"], cutoff=cutoff),
           "partition": part["partition"], "manifest": part["manifest"], "children": part["children"], "recalculated": rows, "dependencies": deps, "logical_request": ident, "unresolved": unresolved,
           "impact": {"graph_dependents": {k.split("@")[0]: {"path": p, "kind": next(d["kind"] for d in part["partition"] if d["key"] == k), "rev": int(k.split("@")[1]), "key": k, "disposition": next(d["disposition"] for d in part["partition"] if d["key"] == k)} for k, p in sorted(part["graph"].items(), key=lambda kv: int(kv[0].split("@")[1]))},
                      "impact_unknown": {d["key"].split("@")[0]: {"kind": d["kind"], "references": d.get("references"), "key": d["key"]} for d in part["partition"] if d["disposition"] == "UNKNOWN_IMPACT"},
                      "not_scannable": part["manifest"]["not_scannable"], "completeness_gaps": part["manifest"]["completeness_gaps"] + (["IMPACT_UNKNOWN_RECORDS"] if part["manifest"]["dispositions"]["UNKNOWN_IMPACT"] else []),
                      "all_updated_claim": part["manifest"]["completeness"] == "COMPLETE"},
           "statement": "a proposed revision for drafts only; accepted evidence, the real archive and old records are unchanged; every affected record is listed with exactly one disposition"}
    out.update({k: v for k, v in extra.items() if k != "content"})
    return out


def preview(desk, assoc_old: dict, assoc_new: dict, *, cutoff: dict | None = None, project: str | None = None) -> dict:
    """ASSOCIATION root (kept from R03-16): a pinned association version replaced by the user's saved version. In memory only."""
    old_s, new_s = snapshot_of_association(assoc_old), snapshot_of_association(assoc_new)
    if (assoc_old["id"], assoc_old["revision"]) == (assoc_new["id"], assoc_new["revision"]) or w.digest(old_s) == w.digest(new_s):   # R0338-IR-05: as in document mode
        exc = DeltaRefusal("SRCREV_NO_CHANGE", "the new association is the same version as (or states exactly the same snapshot as) the association now cited: there is nothing to revise and nothing was written")
        exc.mode = "ASSOCIATION"; raise exc
    project = project if project is not None else assoc_old["body"].get("project")
    key = f'{assoc_old["id"]}@{assoc_old["revision"]}'
    root = {"mode": "ASSOCIATION", "node": ("rec", assoc_old["id"], assoc_old["revision"]), "label": key, "text_token": assoc_old["id"], "exclude_ids": {assoc_old["id"]},
            "new_of": {key: {"id": assoc_new["id"], "rev": assoc_new["revision"], "record": assoc_new, "check_state": _check_state(desk, assoc_new)}},
            "describe": {"mode": "ASSOCIATION", "old": {"id": assoc_old["id"], "rev": assoc_old["revision"]}, "new": {"id": assoc_new["id"], "rev": assoc_new["revision"]}}, "dep_ids": [assoc_old["id"]]}
    part = _partition(desk, root, project, cutoff)
    plans = [c for c in part["children"] if c["kind"] == "FUNDING_PLAN"]
    dif = diff(old_s, new_s, cutoff=cutoff, plan_currency=(plans[0]["body"].get("currency") if plans else None))
    for c in part["children"]:
        if c["kind"] == "FUNDING_PLAN" and dif["support"] == "BLOCKED":
            c["new"]["support"] = "BLOCKED"
    out = _finish(desk, root, part, project, cutoff, {"content": {"old": root["describe"]["old"], "new": root["describe"]["new"], "old_snapshot": old_s, "new_snapshot": new_s}, "diff": dif})
    for r_ in out["recalculated"]:
        r_["status"] = "BLOCKED" if dif["support"] == "BLOCKED" else r_["status"]
    out["documents"] = documents_section(desk, old_s.get("doc_sha256"), new_s.get("doc_sha256"), cutoff)      # R03-38 W05: the documents both versions cite
    out["save_blocked"] = association_block(out["documents"], dif, cutoff)
    if cutoff:                                                                    # R0339-WB-STALE-AVAIL: the saved proposal records the availability it rests on, as in document mode
        out["availability"] = {"old": (out["documents"].get("old") or {}).get("availability"), "new": (out["documents"].get("new") or {}).get("availability"),
                               "association": (dif.get("availability") or {}).get("new")}
    out["by_category"] = by_category(out)
    return out


def _check_state(desk, rec):
    from v9.delta import citectx as CX
    try:
        return CX.check(desk, rec)["state"]
    except DeltaRefusal:
        return "MISSING"


def _publication_of(text) -> dict:
    """A recorded publication time as an availability input: an instant with its offset, or a calendar date with no zone (widened to every
    zone). Anything else is not a publication time."""
    if isinstance(text, str) and _INSTANT.match(text):
        return instant(text)
    if isinstance(text, str) and _DATE.match(text):
        return {"date": text}
    return {}


def document_identity(desk, sha: str, cutoff: dict | None = None) -> dict:
    """R03-38 W05: what this workspace knows about one exact document: title, address(es), the recorded publication (OBSERVED only),
    every retrieval event, whether the archived bytes still verify, and its availability at the research cutoff. Retrieval time is
    never availability; a document without an observed publication time is UNKNOWN at any cutoff. Read-only."""
    from v9.delta import citectx as CX, srcindex as SI
    idx = SI.load(desk.root) or {"documents": {}}; dd = (idx.get("documents") or {}).get(sha) or {}
    _raw, state = CX._open(desk, sha)
    pubs = dd.get("publication") or []; obs = next((p for p in pubs if counts_for_rule(p)), None)
    evs = sorted(({"url": e_.get("url"), "retrieved_at": e_.get("retrieved_at")} for e_ in dd.get("events") or []), key=lambda e_: (str(e_["retrieved_at"]), str(e_["url"])))
    pub = _publication_of(obs["published_at"]) if obs else {}
    seen = rule_times(pubs)
    out = {"sha256": sha, "indexed": bool(dd), "title": (obs or (pubs[0] if pubs else {})).get("title"), "urls": sorted({e_["url"] for e_ in evs if e_["url"]}),
           "published_at": obs["published_at"] if obs else None, "publication_status": "OBSERVED" if obs else "NOT_STATED", "retrievals": evs, "retrieval_count": len(evs),
           "bytes_state": state, "media_type": dd.get("media_type"), "publication": pub}
    if len(seen) > 1:
        out["publications_recorded"] = seen                              # R0339-WB-PUBCONFLICT: every observed publication time of these exact bytes
    if cutoff:
        out["availability"], out["cutoff_basis"] = _decide(seen, pub, cutoff)   # R03-40 wd: the decision and the basis it was computed from, in one call
    else:
        out["availability"] = None
    return out


def counts_for_rule(p: dict) -> bool:
    """R03-40 wd: the one test of whether a recorded publication entry is an input of the historical-cutoff rule (an OBSERVED time). Pages
    use this same predicate to mark which recorded observations the rule used; nothing else decides it."""
    return p.get("published_at_status") == "OBSERVED" and bool(p.get("published_at"))


def rule_times(pubs: list) -> list:
    """Every distinct recorded publication time of one document that the cutoff rule checks, sorted (never chosen by list order)."""
    return sorted({p["published_at"] for p in pubs if counts_for_rule(p)})


def instant_groups(times: list) -> list:
    """R03-40 wd (internal review): the recorded publication texts grouped by the interval availability() reads from them (_interval of
    _publication_of — the engine's own instant comparison). '…12:00:00Z', '…12:00:00+00:00' and '…12:00:00.000Z' are one group; texts the rule
    cannot read are each their own group. More than one group means the recorded times differ; one group written several ways does not."""
    groups: dict = {}
    for t in times:
        try:
            iv = _interval(_publication_of(t))
        except (ValueError, DeltaRefusal):
            iv = None
        k = (iv[0].isoformat(), iv[1].isoformat()) if iv else ("UNREADABLE", str(t))
        groups.setdefault(k, []).append(t)
    return [sorted(v) for _k, v in sorted(groups.items())]


def _decide(seen: list, pub: dict, cutoff: dict) -> tuple:
    """(availability decision, basis). The decision is exactly _availability_all's; the basis states which recorded times it used and the
    state each one gives at the cutoff, taken from the same availability() calls, so a page that shows the basis cannot disagree with it."""
    dec, each = _availability_each(seen, pub, cutoff)
    return dec, {"kind": "RECORDED_PUBLICATION" if seen else "NO_PUBLICATION_RECORDED", "times": list(seen), "each": each, "state": dec["state"],
                 "conflict": bool(dec.get("conflict")), "cutoff": dict(cutoff)}


def _availability_each(seen: list, pub: dict, cutoff: dict) -> tuple:
    if len(seen) < 2:
        dec = availability(pub, cutoff)
        return dec, ({seen[0]: {k: dec[k] for k in ("state", "why") if k in dec}} if seen else {})
    each = {t: availability(_publication_of(t), cutoff) for t in seen}; states = {a_["state"] for a_ in each.values()}
    per = {t: {k: a_[k] for k in ("state", "why") if k in a_} for t, a_ in sorted(each.items())}
    if len(states) == 1:
        return dict(next(iter(each.values())), state=states.pop(), publications=sorted(each)), per
    return {"state": "UNKNOWN", "why": "the recorded publication times of this document disagree about the cutoff: " + "; ".join(f"{t} {a_['state']}" for t, a_ in sorted(each.items())),
            "publications": {t: a_["state"] for t, a_ in sorted(each.items())}, "conflict": True}, per


def _availability_all(seen: list, pub: dict, cutoff: dict) -> dict:
    """R0339-WB-PUBCONFLICT: the same bytes can carry more than one recorded publication time (two source records of one document). The first
    one listed decided availability, so the list order could make a document published after the cutoff AVAILABLE. Every recorded time is now
    checked: one answer when they agree, otherwise UNKNOWN (contradictory records are never resolved by order); nothing is chosen."""
    return _availability_each(seen, pub, cutoff)[0]


def request_basis(new_publication: dict, decision: dict, cutoff: dict) -> dict:
    """R03-40 wd: the basis when a document-mode request states the new document's publication itself (API only): that stated time, not the
    recorded ones, decided availability (preview_document and the save-time recheck)."""
    t_ = (new_publication or {}).get("original") or (new_publication or {}).get("date") or (new_publication or {}).get("utc")
    return {"kind": "PUBLICATION_STATED_IN_REQUEST", "times": [t_] if t_ else [], "each": ({t_: {k: decision[k] for k in ("state", "why") if k in decision}} if t_ else {}),
            "state": decision["state"], "conflict": False, "cutoff": dict(cutoff)}


def documents_section(desk, old_sha: str | None, new_sha: str | None, cutoff: dict | None) -> dict:
    """Old and new document identity side by side, how they relate (same address with different bytes, identical bytes) and the cutoff rule."""
    from v9.delta import source_chrono as SC
    old = document_identity(desk, old_sha, cutoff) if old_sha else None; new = document_identity(desk, new_sha, cutoff) if new_sha else None
    rel = None
    if old and new:
        rel = "IDENTICAL_BYTES" if old_sha == new_sha else ("SAME_ADDRESS_DIFFERENT_BYTES" if set(old["urls"]) & set(new["urls"]) else "DIFFERENT_ADDRESS")
        rel = {"code": rel, "chronology": SC.relate({"sha256": old_sha}, {"sha256": new_sha})["relationship"]}
    return {"old": old, "new": new, "relation": rel, "cutoff": cutoff,
            "rule": "a document is used for a research cutoff only when its recorded publication is on or before that cutoff; retrieval time is never availability; earlier records keep the document they cited"}


def availability_block(docs: dict) -> dict | None:
    """R03-38 W05: why a save at this cutoff must be refused (None when it may proceed). A cutoff is a historical statement: the new document
    must be AVAILABLE at it, otherwise new drafts would rest on information that did not exist (or is not shown to have existed) then."""
    if not docs.get("cutoff") or not docs.get("new"):
        return None
    av = (docs["new"].get("availability") or {}).get("state")
    if av == "AVAILABLE":
        return None
    return {"code": "SRCREV_NOT_AVAILABLE_AT_CUTOFF", "state": av, "published_at": docs["new"].get("published_at"),
            "detail": ("the new document was published after the research cutoff" if av == "UNAVAILABLE" else "the new document's publication time is not shown to be on or before the research cutoff") +
                      "; it cannot support drafts dated at that cutoff. Preview without a cutoff (drafts as of now) or with a cutoff on or after its publication; records at the earlier cutoff keep the old document"}


def association_block(docs: dict, dif: dict, cutoff: dict | None) -> dict | None:
    """R0338-IR-01: the availability rule of document mode applied to an association revision at a cutoff. The document the new association
    pins must itself be AVAILABLE (an unknown publication is not availability), and a publication the association states must be AVAILABLE
    too; an association that pins no document and states no publication is UNKNOWN. None when the save may proceed."""
    if not cutoff:
        return None
    blk = availability_block(docs) if docs.get("new") else None                   # the pinned document's own recorded publication
    if blk:
        return blk
    own = ((dif.get("availability") or {}).get("new") or {}).get("state") or "UNKNOWN"
    if own == "AVAILABLE" or (own == "UNKNOWN" and docs.get("new")):              # no publication stated on the association: its (available) document decides
        return None
    av = own
    return {"code": "SRCREV_NOT_AVAILABLE_AT_CUTOFF", "state": av, "published_at": None,
            "detail": ("the replacement association's publication is after the research cutoff" if av == "UNAVAILABLE" else "the replacement association's publication time is not shown to be on or before the research cutoff") +
                      "; it cannot support drafts dated at that cutoff. Preview without a cutoff or with a later one; records at the earlier cutoff keep the old association"}


CATEGORIES = ("claims", "inputs", "questions", "calculations", "briefs", "workbook_exports", "etf_relationships", "packages", "other", "uncertainty")
_CAT_OF = {"CITATION_CONTEXT": "claims", "CONTEXT_BINDING": "claims", "SUPPORT_PACKET": "packages", "CHECKPOINT": "packages", "FUNDING_PLAN": "calculations", "BRIDGE": "calculations",
           "SENSITIVITY": "calculations", "FINANCING": "calculations", "FIN_COMPARISON": "calculations", "WITNESS": "calculations", "FUNDING_EXPORT": "workbook_exports", "WB_RETURN": "workbook_exports",
           "ETF_HOLDINGS": "etf_relationships", "COMPANY_LINK": "etf_relationships"}


def by_category(pv: dict) -> dict:
    """R03-38 W05: the preview's affected records grouped for a reader (claims, inputs, questions, calculations, briefs, workbook exports, ETF
    relationships, packages) plus the uncertainty that remains. Derived from the closed partition only: nothing is added or dropped, each
    record keeps its one disposition, and an empty category says what was searched rather than 'not affected'."""
    from v9.delta import fbrief as FB
    cats = {c: [] for c in CATEGORIES}
    for d_ in pv.get("partition") or []:
        if d_.get("bookkeeping"):
            continue
        k = d_["kind"]; c = _CAT_OF.get(k)
        if k == "NOTE":
            c = "briefs" if d_.get("disposition") == "CHILD_CREATED" or d_.get("reason") in ("BLOCKED_BY_UNRESOLVED_PLAN",) or (d_.get("regenerated_from")) else "other"
        row = {"key": d_["key"], "kind": k, "disposition": d_["disposition"], "reason": d_.get("reason"), "next": d_.get("next")}
        cats[c or "other"].append(row)
        if d_["disposition"] in ("UNRESOLVED", "UNKNOWN_IMPACT"):
            cats["uncertainty"].append(dict(row, why=d_.get("reason") or d_.get("why") or d_["disposition"]))
    for c_ in pv.get("children") or []:                                           # inputs: each value a revised context passes into a draft
        for ch in c_.get("changes") or []:
            cats["inputs"].append({"key": c_["key"], "item": ch.get("item") or ch.get("operand"), "field": ch.get("field"), "origin": ch.get("origin"), "old": ch.get("old"), "new": ch.get("new"), "warning": ch.get("warning")})
    qd = pv.get("question_dependents") or {}
    for r_ in qd.get("typed") or []:
        cats["questions"].append({"key": f'{r_["thesis_id"]}@{r_["version"]}', "kind": "QUESTION", "disposition": r_["disposition"], "receipt": r_.get("receipt"), "saved": r_.get("saved_result"), "preview": r_.get("preview_result"),
                                  "next": "open the question and preview a new version with the revised bridge (not written by this revision)"})
        cats["briefs"].append({"key": f'brief:{r_["thesis_id"]}@{r_["version"]}', "kind": "QUESTION_BRIEF", "disposition": "FOLLOWS_QUESTION", "next": "generated from the question; it changes when a new question version is saved"})
    for m in qd.get("mentions") or []:
        cats["uncertainty"].append({"key": f'{m["thesis_id"]}@{m["version"]}', "kind": "QUESTION", "disposition": "UNKNOWN_IMPACT", "why": "mentions a revised record without a typed reference"})
    for b_ in qd.get("not_scannable") or []:
        cats["uncertainty"].append({"key": f'question journal line {b_.get("line")}', "kind": "QUESTION", "disposition": "NOT_SCANNABLE", "why": b_.get("why")})
    for b_ in (pv.get("manifest") or {}).get("not_scannable") or []:
        cats["uncertainty"].append({"key": b_.get("id") or f'line {b_.get("line")}', "kind": None, "disposition": "NOT_SCANNABLE", "why": b_.get("why")})
    for g in (pv.get("manifest") or {}).get("completeness_gaps") or []:
        cats["uncertainty"].append({"key": g, "kind": None, "disposition": "COMPLETENESS_GAP", "why": g})
    blk = pv.get("save_blocked")
    if blk:
        cats["uncertainty"].append({"key": "availability", "kind": None, "disposition": blk["code"], "why": blk["detail"]})
    for side in ("old", "new"):
        dd = (pv.get("documents") or {}).get(side) or {}
        if dd and dd.get("bytes_state") != "VERIFIED":
            cats["uncertainty"].append({"key": f'{side} document', "kind": "DOCUMENT", "disposition": dd.get("bytes_state"), "why": "the archived bytes cannot be re-read and re-hashed in this workspace"})
    packages = {"exported_on_download": True, "next": "a project package is built from the current records when it is downloaded: download it again after saving; packages already sent are not tracked by this workspace",
                "affected_project": pv.get("project")}
    counts = {c: len(v) for c, v in cats.items()}
    return {"categories": cats, "counts": counts, "packages": packages, "searched": (pv.get("manifest") or {}).get("union"),
            "rule": "derived from the closed partition: an empty category means no traced or scanned record of that kind depends on the revised source, among the records this workspace can read"}


def preview_document(desk, old_sha: str, new_sha: str, *, project: str, cutoff: dict | None = None, new_publication: dict | None = None) -> dict:
    """DOCUMENT root: the exact old source bytes (S0) replaced by exact new bytes (S1) present in this isolated workspace's archive.
    Every context pinned to S0 is re-resolved against S1; dependents follow in dependency order. In memory only."""
    from v9.delta import citectx as CX
    for s in (old_sha, new_sha):
        if not re.fullmatch(r"[0-9a-f]{64}", s or ""):
            raise DeltaRefusal("SRCREV_INPUT", f"{s!r} is not a document sha256")
    if old_sha == new_sha:                                                       # R03-38 W05: an unchanged revision creates nothing
        raise DeltaRefusal("SRCREV_NO_CHANGE", "the new document is the same bytes as the document now cited: there is nothing to revise and nothing was written")
    if CX._raw(desk, new_sha) is None:
        raise DeltaRefusal("SRCREV_INPUT", "the new document is not verifiable in this workspace's source archive (nothing is fetched)")
    root = {"mode": "DOCUMENT", "node": ("doc", old_sha, None), "label": "doc:" + old_sha, "text_token": old_sha, "old_sha": old_sha, "new_sha": new_sha, "exclude_ids": set(),
            "describe": {"mode": "DOCUMENT", "old_document": old_sha, "new_document": new_sha, "new_publication": new_publication}}
    part = _partition(desk, root, project, cutoff)
    docs = documents_section(desk, old_sha, new_sha, cutoff)                    # R03-38 W05: identity, publication and availability of both documents
    if cutoff:
        avail = {"old": docs["old"]["availability"], "new": availability(new_publication, cutoff) if new_publication else docs["new"]["availability"]}
    else:
        avail = None
    out = _finish(desk, root, part, project, cutoff, {"content": {"old_document": old_sha, "new_document": new_sha}, "availability": avail})
    out["question_dependents"] = question_dependents(desk, {k: p_ for k, p_ in part["graph"].items() if k.startswith("BR-")}, part["children"])     # R03-30 W03 a (outside the transaction)
    out["diff"] = {"class": "DOCUMENT_REVISION", "support": "NEEDS_NEW_CHECK", "fields": {}, "conflicts": [], "rule": "each re-resolved context carries its own derived fields and check state"}
    if avail:
        out["diff"]["availability"] = avail
    out["documents"] = docs
    if new_publication and cutoff:
        docs["new"]["availability"] = avail["new"]; docs["new"]["cutoff_basis"] = request_basis(new_publication, avail["new"], cutoff)   # R03-40 wd: the stated time decided
    out["save_blocked"] = availability_block(docs)
    out["by_category"] = by_category(out)
    return out


def _avail_key(docs: dict) -> list:
    return [(side, (docs.get(side) or {}).get("sha256"), (docs.get(side) or {}).get("published_at"), (docs.get(side) or {}).get("publications_recorded"),
             ((docs.get(side) or {}).get("availability") or {}).get("state")) for side in ("old", "new")]


def _recheck_availability(desk, pv: dict) -> None:
    """R0339-WB-STALE-AVAIL: availability is decided again when the proposal is saved. A preview computed while the new document's recorded
    publication was on or before the cutoff could be saved after that record was corrected to a later time (the dependency digests cover
    research records and archived bytes, not the publication record), so unsupported historical evidence was written. Now: a block that
    applies at save time refuses, and any change of the publication/availability the preview showed is a stale preview. Nothing is written."""
    cutoff = (pv.get("content") or {}).get("cutoff"); docs = pv.get("documents")
    if not cutoff or not isinstance(docs, dict):
        return
    root = pv.get("root") or {}
    old_sha = (docs.get("old") or {}).get("sha256"); new_sha = (docs.get("new") or {}).get("sha256")
    now = documents_section(desk, old_sha, new_sha, cutoff)
    if root.get("mode") == "DOCUMENT":
        if root.get("new_publication") and now.get("new"):
            now["new"]["availability"] = availability(root["new_publication"], cutoff); now["new"]["cutoff_basis"] = request_basis(root["new_publication"], now["new"]["availability"], cutoff)
        blk = availability_block(now)
    else:
        blk = association_block(now, pv.get("diff") or {}, cutoff)
    if blk:
        raise DeltaRefusal(blk["code"], blk["detail"] + " (checked again when saving; nothing was written)")
    if _avail_key(now) != _avail_key(docs):
        raise DeltaRefusal("SRCREV_STALE_PREVIEW", "the recorded publication of a cited document changed since the preview; preview again (nothing was written)")


def _resolve(o, ids):
    """Replace placeholders (@child:KEY, @child:KEY#binding) by the saved records' ids (only the new branch's references change)."""
    if isinstance(o, dict):
        ph = o["id"] if isinstance(o.get("id"), str) and o["id"] in ids and ("rev" in o or "revision" in o) else None
        phc = o["context"] if isinstance(o.get("context"), str) and o["context"] in ids else None
        o = {k: (v if (k == "id" and ph) or (k == "context" and phc) else _resolve(v, ids)) for k, v in o.items()}     # a {id, rev} pair is replaced as a pair, never as an "id@rev" string
        if ph:
            nid, nrev = ids[ph]; o["id"] = nid
            if "rev" in o:
                o["rev"] = nrev
            if "revision" in o:
                o["revision"] = nrev
        if phc:
            o["context"], o["rev"] = ids[phc]
        return o
    if isinstance(o, list):
        return [_resolve(v, ids) for v in o]
    if isinstance(o, str) and o.startswith("@child:"):
        return f"{ids[o][0]}@{ids[o][1]}" if o in ids else o
    if isinstance(o, str) and "@child:" in o:
        for ph, (i, r) in ids.items():
            o = o.replace(ph, f"{i}@{r}")
        return o
    return o


def save(desk, pv: dict, *, name: str = "", project: str | None = None, _interrupt: str | None = None, _interrupt_after: int | None = None) -> dict:
    """One atomic proposal: PREPARED marker -> children (tagged with the transaction, invisible to normal readers) -> proposal -> COMMITTED.
    Rechecks every dependency digest (stale -> refused); the same logical request returns the existing proposal; a PREPARED transaction
    with the same identity resumes, reusing each staged child (one child per intended version, across sessions/restarts)."""
    from v9.delta import citectx as CX, ctxbind as CB, fbrief as FB
    if not R.is_isolated(desk.root):
        raise DeltaRefusal("NOT_AN_ISOLATED_WORKSPACE", "source revisions are proposed only in an isolated (fictional or copied) workspace")
    if _interrupt_after is not None and _interrupt is None:                       # R03-16 test hook kept: -1 = before commit, 0 = before the first child, n = after n children
        _interrupt = "before_commit" if _interrupt_after == -1 else ("before_children" if _interrupt_after == 0 else f"after_child:{_interrupt_after}")
    def hook(point):
        if _interrupt == point:
            raise DeltaRefusal("SRCREV_INTERRUPTED", f"test interruption at {point}")
    st = R.ResearchStore(desk.root); project = project if project is not None else pv.get("project")
    if pv.get("save_blocked"):                                                    # R03-38 W05: a document unavailable at the cutoff supports nothing dated then
        raise DeltaRefusal(pv["save_blocked"]["code"], pv["save_blocked"]["detail"] + " (nothing was written)")
    _recheck_availability(desk, pv)
    now_deps = _deps_digest(desk, [k for k in pv["dependencies"] if not k.startswith("doc:")])
    for k, v in pv["dependencies"].items():
        if k.startswith("doc:"):
            now_deps[k] = {"verified": CX._raw(desk, k[4:]) is not None}
    if now_deps != pv["dependencies"]:
        changed = sorted(k for k in pv["dependencies"] if now_deps.get(k) != pv["dependencies"][k])
        raise DeltaRefusal("SRCREV_STALE_PREVIEW", f"a referenced input changed since the preview ({', '.join(changed)}); preview again (nothing was written)")
    txn = pv["logical_request"][:20]
    marks = [r for r in st.records("REVISION_TXN") if r["body"].get("txn") == txn]
    if marks and marks[-1]["body"]["state"] == "COMMITTED":
        return {"state": "ALREADY_COMMITTED", "txn": txn, "proposal": marks[-1]["body"]["proposal"], "children": marks[-1]["body"]["children"], "completeness": pv["manifest"]["completeness"]}
    if marks and marks[-1]["body"]["state"] == "QUARANTINED":
        raise DeltaRefusal("SRCREV_QUARANTINED", "this request was quarantined after an interruption; preview again")
    hook("before_prepared")
    if not marks:
        st.save("REVISION_TXN", {"schema": TXN_SCHEMA, "txn": txn, "state": "PREPARED", "logical_request": pv["logical_request"], "root": pv["root"], "content": pv["content"], "intended_children": [{"key": c["key"], "kind": c["kind"]} for c in pv["children"]],
                                 "completeness": pv["manifest"]["completeness"]}, name=f"Revision {txn}")
    hook("before_children")
    staged = {}
    for r in st.records():
        sr = (r["body"].get("derived_from") or {}).get("source_revision") if r["body"].get("revision_txn") == txn else None
        if sr:
            staged[sr["key"]] = r
    ids, made, n = {}, [], 0
    for c in pv["children"]:
        k = c["key"]; tag = {"key": k, "txn": txn, "predecessor": c["predecessor"]}
        if c["kind"] == "CITATION_CONTEXT":
            bk = k + "#binding"
            b_rec = staged.get(bk)
            if b_rec is None:
                bb = copy.deepcopy(c["binding_body"]); bb["revision_txn"] = txn; bb["derived_from"] = {"source_revision": dict(tag, key=bk, predecessor=c.get("binding_predecessor"))}
                b_rec = CB.save(desk, bb, project=project, name=f'Context of the revised source ({c["predecessor"]["id"]})')
            ids[f"@child:{k}#binding"] = (b_rec["id"], b_rec["revision"])
            rec = staged.get(k)
            if rec is None:
                body = copy.deepcopy(c["body"]); body["binding"] = {"id": b_rec["id"], "rev": b_rec["revision"]}; body["project"] = project; body["revision_txn"] = txn
                body["derived_from"] = {"source_revision": tag, "context": c["predecessor"], "derived_from_new_bytes": c["derived"]}
                rec = st.save("CITATION_CONTEXT", body, name=f'Citation context (revised source): {body["citation"].get("fact_id")}')
        elif c["kind"] == "FUNDING_PLAN":
            rec = staged.get(k)
            if rec is None:
                body = _resolve(copy.deepcopy(c["body"]), ids); body["revision_txn"] = txn; body["project"] = project; body["semantics"] = F.sem(body); body["derived_from"]["source_revision"] = tag
                for x in F._context_items(body):
                    cr = x.get("context_ref")
                    if isinstance(cr, dict) and cr.get("recorded_state") is None and cr.get("id"):
                        try:
                            cr["recorded_state"] = CX.check(desk, st.get(cr["id"], cr["rev"]))["state"]
                        except DeltaRefusal:
                            cr["recorded_state"] = "MISSING"
                F.validate(F.plan_body({"body": body}))
                rec = st.save("FUNDING_PLAN", body, name=f'{c["body"].get("label") or "Plan"}')
        elif c["kind"] == "BRIDGE":                                              # R03-30 W03 b: a bridge re-read on the new bytes
            rec = staged.get(k)
            if rec is None:
                body = copy.deepcopy(c["body"]); body["revision_txn"] = txn; body["project"] = project if project is not None else body.get("project"); body["derived_from"] = {"source_revision": tag, "bridge": c["predecessor"]}
                rec = st.save("BRIDGE", body, name=f'Period bridge (revised source): {c["predecessor"]["id"]}')
        else:
            rec = staged.get(k)
            if rec is None:
                pid_, prev_ = ids[f'@child:{c["plan_child"]}']; plan_rec = st.get(pid_, prev_)
                body = FB.compose(desk, plan_rec); body["project"] = project; body["revision_txn"] = txn; body["derived_from"] = {"source_revision": tag, "brief": c["predecessor"], "plan": {"id": pid_, "rev": prev_}}
                rec = st.save("NOTE", body, name=f'Brief: {plan_rec["name"]} (revised source)')
        ids[f"@child:{k}"] = (rec["id"], rec["revision"]); made.append({"key": k, "kind": c["kind"], "id": rec["id"], "revision": rec["revision"]}); n += 1
        hook(f"after:{k}"); hook(f"after_child:{n}")
    staged_prop = [r for r in st.records("SOURCE_REVISION") if r["body"].get("revision_txn") == txn]
    prop = staged_prop[-1] if staged_prop else st.save("SOURCE_REVISION", {"schema": SCHEMA, "semantics": SEMANTICS, "type_map": TYPE_MAP, "revision_txn": txn, "logical_request": pv["logical_request"], "root": pv["root"], "content": pv["content"],
                                                                         "diff": pv.get("diff"), "availability": pv.get("availability"), "partition": _resolve(pv["partition"], ids), "manifest": pv["manifest"],
                                                                         "impact": {k: pv["impact"][k] for k in ("graph_dependents", "impact_unknown", "not_scannable", "completeness_gaps", "all_updated_claim")},
                                                                         "recalculated": pv["recalculated"], "unresolved": pv["unresolved"], "dependencies": pv["dependencies"], "children": made, "project": project,
                                                                         "completeness": pv["manifest"]["completeness"], "partial_set": pv["manifest"]["partial_set"],
                                                                         "acceptance": "NONE (draft proposal; no source acceptance, no approval)"}, name=name or f"Source revision {txn[:8]}")
    hook("before_commit")
    st.save("REVISION_TXN", {"schema": TXN_SCHEMA, "txn": txn, "state": "COMMITTED", "proposal": {"id": prop["id"], "revision": prop["revision"]}, "children": [{"id": m["id"], "revision": m["revision"]} for m in made]}, name=f"Revision {txn}")
    hook("after_commit")
    return {"state": "COMMITTED", "txn": txn, "proposal": {"id": prop["id"], "revision": prop["revision"]}, "children": [{"id": m["id"], "revision": m["revision"]} for m in made], "made": made, "completeness": pv["manifest"]["completeness"]}


def incomplete(desk) -> list:
    st = R.ResearchStore(desk.root); last = {}
    for r in st.records("REVISION_TXN"):
        last[r["body"]["txn"]] = r["body"]
    return [b for b in last.values() if b["state"] == "PREPARED"]


def quarantine(desk, txn: str) -> dict:
    st = R.ResearchStore(desk.root)
    st.save("REVISION_TXN", {"schema": TXN_SCHEMA, "txn": txn, "state": "QUARANTINED", "note": "interrupted before commit; its staged children stay invisible to normal readers"}, name=f"Revision {txn}")
    return {"txn": txn, "state": "QUARANTINED"}


# ---------------------------------------------------------------- bounded joint sensitivity
def sensitivity(plan: dict, axes: list, apply_fn, *, cap: int = MAX_SENS, start: int = 0, prior: list | None = None) -> dict:
    """axes: [(name, [values...])] in the declared order; combinations are enumerated lexicographically (last axis fastest).
    The count is computed before anything runs; at most `cap` are tested from `start`; the untested remainder is listed exactly."""
    names = [a for a, _ in axes]; space = [list(v) for _, v in axes]; total = math.prod(len(v) for v in space)
    if total > 10_000:
        raise DeltaRefusal("SENS_LIMIT", f"{total} combinations exceed the declared bound; narrow the axes (nothing was run)")
    rows = list(prior or []); n = start
    for combo in itertools.islice(itertools.product(*space), start, None):
        if len(rows) >= cap:
            break
        try:
            res = F.run(apply_fn(copy.deepcopy(plan), dict(zip(names, combo))))
        except DeltaRefusal as exc:                                           # R0327-SENS-03: a variant the engine refuses is an impossible combination
            res = {"state": "INVALID", "problems": [{"code": exc.code, "detail": str(exc)}], "claim": {"state": "NOT_SHOWN"}}
        s0 = res["scenarios"][0]["outcomes"] if res.get("scenarios") else {}
        vec = {"states": res.get("obligation_states"), "paid": {x["id"]: x["paid"] for x in s0.get("obligations", [])}, "unpaid": {x["id"]: x["unpaid"] for x in s0.get("obligations", [])}, "end_cash": s0.get("end_cash")}
        row = {"index": n, "combo": dict(zip(names, combo)), "outcome": vec, "claim": res["claim"]["state"]}
        if res.get("state") == "INVALID":
            row["excluded"] = {"reason": sorted({p_.get("code") or "INVALID" for p_ in res.get("problems") or []}) or ["INVALID"], "detail": [p_.get("detail") for p_ in res.get("problems") or []][:4]}
        rows.append(row); n += 1
    tested_idx = {r["index"] for r in rows}
    untested = [dict(zip(names, c)) for i, c in enumerate(itertools.product(*space)) if i not in tested_idx]
    excluded = [r for r in rows if _excluded(r)]
    # where does each axis matter? pairs of TESTED, computable combinations differing only in that axis with different outcomes.
    # R0327-SENS-03: an impossible (excluded) combination has no financial outcome and is never one side of such a pair.
    matters = {}
    ok_rows = [r for r in rows if not _excluded(r)]
    for ax in names:
        hits = []
        for r1 in ok_rows:
            for r2 in ok_rows:
                if r1["index"] < r2["index"] and all(r1["combo"][k] == r2["combo"][k] for k in names if k != ax) and r1["combo"][ax] != r2["combo"][ax]:
                    if r1["outcome"] != r2["outcome"]:
                        hits.append({k: r1["combo"][k] for k in names if k != ax})
        matters[ax] = {"differs_in_tested_context": hits, "general": "UNKNOWN" if untested else ("MATTERS" if hits else "UNCHANGED_IN_EVERY_TESTED_CASE")}
    return {"schema": SENS_SCHEMA, "axes": [{"name": a, "values": v} for a, v in axes], "order": "lexicographic, last axis fastest", "total": total, "cap": cap, "start": start, "cursor": n,
            "tested": rows, "untested": untested, "matters": matters, "complete": not untested, "excluded": [r["index"] for r in excluded],
            "statement": "differences among tested combinations only; with untested combinations the general conclusion is unknown; an impossible combination is listed with its reason and is not a tested financial case; no probability, value or ranking"}


def _excluded(row: dict) -> bool:
    """R0327-SENS-03: only the explicit flag counts (a BLOCKED variant also has an empty outcome but is unresolved, not impossible);
    rows saved before R03-27 carry no flag and keep their recorded meaning."""
    return "excluded" in row


SENS_FIELDS = ("gross", "amount", "fee.amount")                # the action fields a value axis may set (existing apply_spec paths)
SENS_NAME = re.compile(r"^[A-Za-z][A-Za-z0-9_]{0,15}$")
SENS_MAX_AXES, SENS_MAX_VALUES = 4, 10


def validate_spec(plan: dict, spec: dict) -> list:
    """R03-27 W02: the declared finite domain of a plan, checked before anything runs. Returns [(name, values)] in declared order.
    Condition axes are {false, true} and include listed actions only when every named condition axis is true; value axes list amounts
    (non-negative decimals, at most 10 values) and set one field of one listed action. Nothing else is accepted (no code, no ranges)."""
    if not isinstance(spec, dict) or not isinstance(spec.get("axes"), list) or not spec["axes"]:
        raise DeltaRefusal("SENS_SPEC", "no declared conditions: declare at least one condition or value list")
    acts = {a.get("id"): a for a in plan.get("actions") or [] if isinstance(a, dict)}
    if len(spec["axes"]) > SENS_MAX_AXES:
        raise DeltaRefusal("SENS_SPEC", f"at most {SENS_MAX_AXES} declared conditions")
    kinds, names = {}, []
    for a in spec["axes"]:
        nm, vals = a.get("name"), a.get("values")
        if not isinstance(nm, str) or not SENS_NAME.match(nm) or nm in names:
            raise DeltaRefusal("SENS_SPEC", f"condition name {nm!r}: a letter, then letters, digits or _ (16 characters at most), each name once")
        if not isinstance(vals, list) or not vals or len(vals) > SENS_MAX_VALUES or len({json.dumps(v) for v in vals}) != len(vals):
            raise DeltaRefusal("SENS_SPEC", f"{nm}: between 1 and {SENS_MAX_VALUES} distinct values")
        if all(isinstance(v, bool) for v in vals):
            if vals != [False, True]:
                raise DeltaRefusal("SENS_SPEC", f"{nm}: a condition takes the values false, true in that order")
            kinds[nm] = "BOOL"
        else:
            for v in vals:
                if isinstance(v, bool) or not isinstance(v, str) or not re.fullmatch(r"\d+(\.\d+)?", v):
                    raise DeltaRefusal("SENS_SPEC", f"{nm}: {v!r} is not a non-negative amount (digits and an optional decimal point)")
            kinds[nm] = "VALUES"
        names.append(nm)
    for aid, conds in (spec.get("include") or {}).items():
        if aid not in acts:
            raise DeltaRefusal("SENS_SPEC", f"include: {aid} is not a listed action of this plan revision")
        if not conds or any(c not in kinds or kinds[c] != "BOOL" for c in conds):
            raise DeltaRefusal("SENS_SPEC", f"include {aid}: name declared conditions (false/true) only")
    for s_ in spec.get("set") or []:
        if s_.get("action") not in acts:
            raise DeltaRefusal("SENS_SPEC", f"set: {s_.get('action')} is not a listed action of this plan revision")
        if s_.get("field") not in SENS_FIELDS:
            raise DeltaRefusal("SENS_SPEC", f"set {s_.get('action')}: field must be one of {', '.join(SENS_FIELDS)}")
        if kinds.get(s_.get("axis")) != "VALUES":
            raise DeltaRefusal("SENS_SPEC", f"set {s_.get('action')}: {s_.get('axis')!r} is not a declared value list")
    used = set(c for cs in (spec.get("include") or {}).values() for c in cs) | {s_["axis"] for s_ in spec.get("set") or []}
    unused = [n for n in names if n not in used]
    if unused:
        raise DeltaRefusal("SENS_SPEC", f"{', '.join(unused)}: declared but not used by any listed action (it could not change anything)")
    total = math.prod(len(a["values"]) for a in spec["axes"])
    if total > 10_000:
        raise DeltaRefusal("SENS_LIMIT", f"{total} combinations exceed the declared bound; narrow the axes (nothing was run)")
    return [(a["name"], a["values"]) for a in spec["axes"]]


def run_matches(run_body: dict, plan_rec: dict, axes: list) -> str | None:
    """R0327-SENS-01: a saved run's cursor continues only on the exact plan revision and domain it was computed on. Returns None when
    it may continue, else the reason (the plan changed, or its declared domain changed). A source revision makes a new plan: refused too."""
    p = run_body.get("plan") or {}
    if p.get("id") != plan_rec["id"] or p.get("revision") != plan_rec["revision"]:
        return f'this run was computed on {p.get("id")} revision {p.get("revision")}; the plan is now {plan_rec["id"]} revision {plan_rec["revision"]}'
    if [(a["name"], a["values"]) for a in run_body.get("axes") or []] != [(n, list(v)) for n, v in axes]:
        return "the declared conditions changed since this run"
    return None


def apply_spec(spec: dict):
    """A declarative mapping from axis values to a plan variant: include an action only when all its condition axes are true; set
    an action field from an axis value."""
    def fn(plan, combo):
        acts = []
        for a in plan.get("actions") or []:
            inc = spec.get("include", {}).get(a["id"])
            if inc and not all(combo.get(c) for c in inc):
                continue
            a = copy.deepcopy(a)
            for st_ in spec.get("set", []):
                if st_["action"] == a["id"]:
                    tgt = a
                    *path, last = st_["field"].split(".")
                    for p_ in path:
                        tgt = tgt.setdefault(p_, {})
                    tgt[last] = str(combo[st_["axis"]])
            acts.append(a)
        plan["actions"] = acts
        return plan
    return fn


# ---------------------------------------------------------------- R03-39 wc (T9/T10): next actions for what a document revision does not re-derive
def handoffs(pv: dict) -> list:
    """Records of a DOCUMENT revision (preview or saved proposal) that the user updates on their own page: a holdings snapshot read from the
    revised document is reloaded from the new document (HOLDINGS_RELOAD_REQUIRED); a company link is rechecked and saved as a new version.
    Read-only; nothing here changes a disposition, the logical request or the save."""
    root = pv.get("root") or {}
    if root.get("mode") != "DOCUMENT":
        return []
    out = []
    for d in pv.get("partition") or []:
        rid, _, rev = d["key"].partition("@")
        if d.get("reason") == "HOLDINGS_RELOAD_REQUIRED":
            out.append({"action": "HOLDINGS_RELOAD", "record": rid, "revision": int(rev or 0), "new_document": root.get("new_document")})
        elif d.get("kind") == "COMPANY_LINK" and d.get("disposition") == "NOT_VERSIONED_BY_DESIGN" and d.get("reason") == "COMPANY_LINK":
            out.append({"action": "LINK_RECHECK", "record": rid, "revision": int(rev or 0), "new_document": root.get("new_document")})
    return out
