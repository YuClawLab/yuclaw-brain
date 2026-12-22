"""Bounded inventory of the archived evidence (V10 R03-12 W1), and the citation map that points into it.

The archive is scattered over run/v10/sources, run/evidence and run/research; only part of it is reachable through the fetch
logs that source_view.roots() knows. This module records what exists, keyed by CONTENT (sha256):

  document    bytes, media type, role, every path holding those bytes
  event       one retrieval (url, time, log that says so). The same bytes retrieved twice are one document with two events; the
              same URL with different bytes is two documents. Nothing here overwrites an earlier event.
  publication what the ledger's Source record establishes (publication time and its status), never a file modification time.

Roles keep unlike things apart: an original filing, a filing index, a submissions index, a companyfacts aggregate, a text
derivative, a fetch log, an engineering report and a fixture are different kinds of evidence.

Bounds: walks only the given roots, never follows symlinks, limits depth, file count and file size, skips generated journey and
browser-evidence directories, and records every exclusion with a reason. It reads no home directory, credential or project file
because no such root is ever passed. The index is a derived file and can be deleted and rebuilt; it changes no source byte."""
from __future__ import annotations

import hashlib
import json
import os
import pathlib
import re

from v9.delta.contracts import DeltaRefusal
from v9.delta import jsonl_tail as JT

SCHEMA = "yuclaw.source-index/1"
INDEX_REL = ("v10", "sources", "index_r0312", "SOURCE_INDEX.json")
MAX_FILE_BYTES = 64_000_000
MAX_FILES = 20_000
MAX_DEPTH = 8
DEFAULT_ROOTS = ("v10/sources", "evidence", "research")
SKIP_DIR = re.compile(r"^(V10_|N_journey|N_preview|B0\d_|B1\d_|LATEST|CIFR_formula|index_r0312$|__pycache__$)")
EXT = {".htm": "text/html", ".html": "text/html", ".pdf": "application/pdf", ".txt": "text/plain", ".json": "application/json", ".jsonl": "application/x-ndjson", ".csv": "text/csv", ".md": "text/markdown", ".bin": "application/octet-stream"}
LOG_NAME = re.compile(r"^(SEC_FETCH|FETCH(_[\w.-]+)?|FETCH\d|fetch_log\w*|[A-Z_]+_FETCH|FETCH_RECONSTRUCTED_first_call|SOURCE_PACKET_MANIFEST)\.jsonl?$")
ROLES = ("ORIGINAL_DOCUMENT", "FILING_INDEX", "SUBMISSIONS_INDEX", "AGGREGATE_COMPANYFACTS", "TEXT_DERIVATIVE", "ORPHAN_TEXT", "FETCH_LOG", "INTEGRITY_RECORD", "ENGINEERING_REPORT", "ENGINEERING_RECORD", "HTTP_CACHE", "FIXTURE")
_cache: dict = {}


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def log_entries(p: pathlib.Path) -> list:
    """Normalize the fetch-log shapes actually present. A file that does not parse yields no entries (reported by the caller)."""
    try:
        txt = p.read_text(errors="replace")
        if p.suffix == ".jsonl":
            raw = [json.loads(x) for x in JT.split(txt) if x.strip()]            # R0338-IR-02: records are "\n" lines
        else:
            d = json.loads(txt)
            raw = d if isinstance(d, list) else d.get("documents") or d.get("sources") or []
    except ValueError:
        return []
    out = []
    for x in raw:
        if not isinstance(x, dict) or not x.get("url") or not x.get("sha256"):
            continue
        st = x.get("status")
        if isinstance(st, str) and st != "RETRIEVED":
            continue
        out.append({"name": x.get("name") if p.name != "SOURCE_PACKET_MANIFEST.json" else x.get("path"), "url": x["url"], "sha256": x["sha256"], "retrieved_at": x.get("retrieved_at"),
                    "final_url": x.get("final_url"), "content_type": x.get("content_type"), "reconstructed": "RECONSTRUCTED" in p.name})
    return out


def classify(path: pathlib.Path, fictional: bool = False) -> str:
    n = path.name; low = n.lower()
    if fictional:
        return "FIXTURE"
    if LOG_NAME.match(n):
        return "FETCH_LOG"
    if n in ("SHA256SUMS", "EVIDENCE_STATUS.txt") or low.startswith("retrieved_at") or n == "ACCESS.json":
        return "INTEGRITY_RECORD"
    if n.startswith(("PROBE", "NOTE", "RESEARCH_REQUESTS", "SOURCE_DELIVERY_RECEIPT")) or path.suffix == ".md":
        return "ENGINEERING_REPORT"
    if path.suffix == ".bin":
        return "HTTP_CACHE"
    if "companyfacts" in low:
        return "AGGREGATE_COMPANYFACTS"
    if "submissions" in low:
        return "SUBMISSIONS_INDEX"
    if re.search(r"(_index\.htm|-index\.html?|^index\.json$|index\.htm$)", low):
        return "FILING_INDEX"
    if path.suffix == ".txt":
        return "TEXT_DERIVATIVE" if derivative_of(path) else "ORPHAN_TEXT"
    if path.suffix in (".htm", ".html", ".pdf", ".csv"):
        return "ORIGINAL_DOCUMENT"
    return "ENGINEERING_RECORD"


_DERIVED_NAMES = {"LUN_Q3.txt": "LUN_2026_q3.pdf", "TOU_Q3.txt": "TOU_Q3_2026_MDA_FS.pdf"}


def derivative_of(path: pathlib.Path) -> pathlib.Path | None:
    """The sibling original of a text file: same stem, or an exact pair recorded above. A text file with no such sibling is ORPHAN_TEXT: its origin is not asserted."""
    if path.name in _DERIVED_NAMES:
        s = path.with_name(_DERIVED_NAMES[path.name])
        return s if s.is_file() else None
    for ext in (".pdf", ".htm", ".html"):
        s = path.with_suffix(ext)
        if s.is_file():
            return s
    return None


def _walk(base: pathlib.Path, excluded: list, rel_to: pathlib.Path):
    n = 0
    for dp, dirs, files in os.walk(base, followlinks=False):
        here = pathlib.Path(dp); depth = len(here.relative_to(base).parts)
        keep = []
        for d in sorted(dirs):
            full = here / d
            if full.is_symlink():
                excluded.append({"path": str(full.relative_to(rel_to)), "reason": "SYMLINK_NOT_FOLLOWED"})
            elif SKIP_DIR.match(d):
                excluded.append({"path": str(full.relative_to(rel_to)), "reason": "GENERATED_EVIDENCE_DIRECTORY"})
            elif depth + 1 > MAX_DEPTH:
                excluded.append({"path": str(full.relative_to(rel_to)), "reason": "DEPTH_LIMIT"})
            else:
                keep.append(d)
        dirs[:] = keep
        for f in sorted(files):
            p = here / f; rel = str(p.relative_to(rel_to))
            if p.is_symlink():
                excluded.append({"path": rel, "reason": "SYMLINK_NOT_FOLLOWED"}); continue
            if p.suffix not in EXT and p.name != "SHA256SUMS":
                excluded.append({"path": rel, "reason": "UNSUPPORTED_EXTENSION"}); continue
            if p.stat().st_size > MAX_FILE_BYTES:
                excluded.append({"path": rel, "reason": "OVERSIZED", "bytes": p.stat().st_size}); continue
            n += 1
            if n > MAX_FILES:
                excluded.append({"path": str(base.relative_to(rel_to)), "reason": "FILE_COUNT_LIMIT"}); return
            yield p


def _ident(p, st) -> tuple:
    """R03-43 xc (R0342-WB-05, same class as history_presence._stat): a cached read is reused only for the same file in the same state. Size and
    mtime alone miss a chmod (a file that became unreadable kept answering from the cache) and a same-size file swapped in with its mtime kept."""
    return (str(p), st.st_mtime_ns, st.st_size, st.st_dev, st.st_ino, st.st_mode, st.st_ctime_ns)


def ledger_records(ledger_file) -> dict:
    """Source versions and current Facts from the append-only ledger, read-only. Missing ledger is an empty result, not an error."""
    p = pathlib.Path(ledger_file)
    if not p.is_file():
        return {"sources": {}, "facts": {}, "reviews": {}}
    st = p.stat(); key = _ident(p, st)
    if _cache.get("ledger", (None,))[0] == key:
        return _cache["ledger"][1]
    src, facts, reviews = {}, {}, {}
    from v3.receipts.contracts import digest as _dg
    from v9.delta.store import GENESIS, chain_refusal
    tip = GENESIS; seq = 0
    for line in JT.split(p.read_text()):                                        # R0338-IR-02: records are "\n" lines
        if not line.strip():
            continue
        ev = json.loads(line); seq += 1
        if not isinstance(ev, dict) or ev.get("prev_hash") != tip or _dg({k: v for k, v in ev.items() if k != "event_hash"}) != ev.get("event_hash"):
            raise chain_refusal({"problem": "CHAIN_BREAK", "seq": ev.get("seq", seq) if isinstance(ev, dict) else seq})     # R0340-INT-02: read as the chain it is,
        tip = ev["event_hash"]                                                   # never an altered fact shown as current
        e = ev.get("payload") or {}
        if e.get("kind") == "Source":
            src.setdefault(e["source_id"], {})[int(e.get("version") or 1)] = e
        elif e.get("kind") == "Fact":
            facts[e["fact_id"]] = e                                # later records replace earlier ones as the current fact
        elif e.get("kind") == "FactReview":
            reviews.setdefault(e.get("fact_id"), []).append(e)
    out = {"sources": src, "facts": facts, "reviews": reviews}
    _cache["ledger"] = (key, out)
    return out


def ledger_source_events(ledger_file) -> dict:
    """R03-40 wd: who recorded each Source version and when, read-only from the ledger's own event lines: {"state": PRESENT|ABSENT|UNREADABLE,
    "events": {(source_id, version): {recorded_at, actor, seq, sha256, published_at, published_at_status, observed_at, available_as_of,
    supersedes}}}. ledger_records() keeps only payloads; this keeps the envelope's recorded_at/actor. Nothing is written or repaired. A line that
    does not continue the digest chain (or is not a record) makes the whole ledger UNREADABLE here: no envelope value of it is shown."""
    p = pathlib.Path(ledger_file)
    if not p.is_file():
        return {"state": "ABSENT", "events": {}}
    st = p.stat(); key = _ident(p, st)
    if _cache.get("ledger_src_ev", (None,))[0] == key:
        return _cache["ledger_src_ev"][1]
    evs: dict = {}
    from v3.receipts.contracts import digest as _dg
    from v9.delta.store import GENESIS
    tip = GENESIS
    try:
        for line in JT.split(p.read_text()):
            if not line.strip():
                continue
            ev = json.loads(line)
            if not isinstance(ev, dict) or ev.get("prev_hash") != tip or _dg({k: v for k, v in ev.items() if k != "event_hash"}) != ev.get("event_hash"):
                raise ValueError("chain break")                                   # IR40-03: as ledger_records (R0340-INT-02): a broken chain is not provenance
            tip = ev["event_hash"]; e = ev.get("payload") or {}
            if ev.get("record_kind", e.get("kind")) == "Source" and e.get("source_id"):
                evs[(e["source_id"], int(e.get("version") or 1))] = {"recorded_at": ev.get("recorded_at"), "actor": ev.get("actor"), "seq": ev.get("seq"),
                                                                    **{k: e.get(k) for k in ("sha256", "published_at", "published_at_status", "observed_at", "available_as_of", "supersedes")}}
    except (OSError, ValueError, TypeError, AttributeError):
        out = {"state": "UNREADABLE", "events": {}}
    else:
        out = {"state": "PRESENT", "events": evs}
    _cache["ledger_src_ev"] = (key, out)
    return out


def ledger_file_for(desk_root) -> pathlib.Path:
    return pathlib.Path(desk_root).resolve().parent / "research" / "ledger" / "delta.jsonl"


def build(run_root, *, roots=DEFAULT_ROOTS, ledger_file=None, fictional_roots=()) -> dict:
    """Walk the bounded roots under run_root. Paths in the result are relative to run_root."""
    run = pathlib.Path(run_root).resolve(); excluded: list = []; docs: dict = {}; logs = []; unparsable = []
    for r in roots:
        base = (run / r).resolve()
        if run not in base.parents and base != run:
            raise DeltaRefusal("SOURCE_INDEX", f"root {r} is outside the run directory")
        if not base.is_dir():
            excluded.append({"path": r, "reason": "ROOT_ABSENT"}); continue
        for p in _walk(base, excluded, run):
            b = p.read_bytes(); h = _sha(b); rel = str(p.relative_to(run)); fict = any(rel.startswith(x) for x in fictional_roots)
            d = docs.setdefault(h, {"sha256": h, "bytes": len(b), "media_type": EXT.get(p.suffix, "application/octet-stream"), "roles": [], "paths": [], "events": [], "publication": [], "derived_from": []})
            d["paths"].append(rel); role = classify(p, fict)
            if role not in d["roles"]:
                d["roles"].append(role)
            if role == "TEXT_DERIVATIVE":
                o = derivative_of(p); d["derived_from"].append({"path": str(o.relative_to(run)), "original_sha256": _sha(o.read_bytes()), "tool": "NOT_RECORDED_WHEN_CREATED"})
            if role == "FETCH_LOG":
                es = log_entries(p); logs.append({"path": rel, "entries": len(es)})
                if not es:
                    unparsable.append(rel)
    # second pass: attach events to content, so the order of the walk does not matter
    seen_logs = sorted(x["path"] for x in logs)
    for rel in seen_logs:
        for e in log_entries(run / rel):
            d = docs.get(e["sha256"])
            ev = {"url": e["url"], "retrieved_at": e["retrieved_at"], "log": rel, "final_url": e["final_url"], "content_type": e["content_type"], "reconstructed": e["reconstructed"]}
            if d is not None and ev not in d["events"]:
                d["events"].append(ev)
    led = ledger_records(ledger_file) if ledger_file else {"sources": {}, "facts": {}, "reviews": {}}
    matched = 0; absent = []
    for sid, vers in led["sources"].items():
        for v, s in sorted(vers.items()):
            if not s.get("sha256"):
                continue
            d = docs.get(s["sha256"])
            if d is None:
                absent.append({"source_id": sid, "version": v, "sha256": s["sha256"], "url": s.get("url")}); continue
            matched += 1
            d["publication"].append({"source_id": sid, "version": v, "url": s.get("url"), "title": s.get("title"), "form": s.get("form"), "issuer": s.get("issuer"), "accession": s.get("accession"), "published_at": s.get("published_at"), "published_at_status": s.get("published_at_status"), "available_as_of": s.get("available_as_of"), "rights": s.get("rights"), "fictional": bool(s.get("fictional"))})
            if s.get("url"):
                ev = {"url": s["url"], "retrieved_at": s.get("observed_at"), "log": f"ledger:{sid}#v{v}", "final_url": None, "content_type": None, "reconstructed": False}
                if not any(x["url"] == ev["url"] and x["log"] == ev["log"] for x in d["events"]):
                    d["events"].append(ev)
    roles = {}
    for d in docs.values():
        for r in d["roles"]:
            roles[r] = roles.get(r, 0) + 1
    urls: dict = {}
    for d in docs.values():
        for e in d["events"]:
            urls.setdefault(e["url"], set()).add(d["sha256"])
    return {"schema": SCHEMA, "roots": list(roots), "limits": {"max_file_bytes": MAX_FILE_BYTES, "max_files_per_root": MAX_FILES, "max_depth": MAX_DEPTH}, "counts": {"documents": len(docs), "paths": sum(len(d["paths"]) for d in docs.values()), "by_role": dict(sorted(roles.items())),
            "urls": len(urls), "urls_with_several_versions": sum(1 for v in urls.values() if len(v) > 1), "documents_with_no_event": sum(1 for d in docs.values() if not d["events"]), "ledger_sources_matched": matched, "ledger_sources_absent": len(absent)},
            "documents": dict(sorted(docs.items())), "excluded": excluded, "fetch_logs": logs, "unparsable_logs": unparsable, "ledger_sources_absent": absent}


def index_path(desk_root) -> pathlib.Path:
    return pathlib.Path(desk_root).resolve().parent.joinpath(*INDEX_REL)


def load(desk_root) -> dict | None:
    p = index_path(desk_root)
    if not p.is_file():
        return None
    st = p.stat(); key = _ident(p, st)
    if _cache.get("index", (None,))[0] == key:
        return _cache["index"][1]
    doc = json.loads(p.read_text())
    if doc.get("schema") != SCHEMA:
        raise DeltaRefusal("SOURCE_INDEX", f"unsupported source index schema {doc.get('schema')!r}")
    by_url: dict = {}
    for d in doc["documents"].values():
        for e in d["events"]:
            by_url.setdefault(e["url"], {}).setdefault(d["sha256"], []).append(e)
    doc["_by_url"] = by_url
    _cache["index"] = (key, doc)
    return doc


CHECK_LIMITS = {"max_files": 100, "max_file_bytes": 16 * 1024 * 1024, "max_total_bytes": 64 * 1024 * 1024, "max_seconds": 5.0}


class CheckBudget:
    """R03-17a: one request-local recheck of pinned source bytes (e.g. every context a plan cites). Bounded by CHECK_LIMITS (or a
    stricter caller value); an exceeded bound makes the remaining documents NOT_CHECKED_LIMIT — never a conflict, never support.
    Bytes are streamed and hashed; each document hash is read at most once per request."""

    def __init__(self, limits: dict | None = None):
        import time
        self.limits = {k: min(v, (limits or {}).get(k, v)) for k, v in CHECK_LIMITS.items()}
        self.t0 = time.monotonic(); self.files = 0; self.bytes = 0; self.cache = {}; self.exceeded = []

    def left_s(self) -> float:
        import time
        return self.limits["max_seconds"] - (time.monotonic() - self.t0)

    def admit(self, size: int) -> str | None:
        if self.files + 1 > self.limits["max_files"]:
            return "max_files"
        if size > self.limits["max_file_bytes"]:
            return "max_file_bytes"
        if self.bytes + size > self.limits["max_total_bytes"]:
            return "max_total_bytes"
        if self.left_s() <= 0:
            return "max_seconds"
        self.files += 1; self.bytes += size
        return None


def open_verified(desk_root, sha: str, *, budget: CheckBudget | None = None) -> dict | None:
    """The first indexed path whose bytes still hash to `sha`, inside the run directory. A mismatch is reported, never served.
    R03-17a: an unreadable file is reported (unreadable), never raised; a path that is absent is reported (missing); symlinks are
    resolved and a target outside the run directory is never read (outside_root); with a `budget` the read is streamed and bounded
    (not_checked_limit)."""
    if budget is not None and sha in budget.cache:
        return budget.cache[sha]
    idx = load(desk_root)
    d = (idx or {}).get("documents", {}).get(sha)
    if not d:
        return None
    run = pathlib.Path(desk_root).resolve().parent; bad, missing, unreadable, limited, outside = [], [], [], [], []
    for rel in d["paths"]:
        try:
            p = (run / rel).resolve()
        except (OSError, RuntimeError):
            unreadable.append(rel); continue
        if run not in p.parents:
            outside.append(rel); continue
        try:
            if not p.is_file():
                missing.append(rel); continue
            size = p.stat().st_size
        except OSError:
            unreadable.append(rel); continue
        if size > MAX_FILE_BYTES:
            limited.append(rel); continue
        if budget is not None:
            why = budget.admit(size)
            if why:
                limited.append(rel); budget.exceeded.append({"sha256": sha, "path": rel, "limit": why}); continue
        try:
            h = hashlib.sha256(); parts = []
            with open(p, "rb") as f:
                while True:
                    if budget is not None and budget.left_s() <= 0:
                        raise TimeoutError
                    ch = f.read(1 << 20)
                    if not ch:
                        break
                    h.update(ch); parts.append(ch)
            b = b"".join(parts)
        except TimeoutError:
            limited.append(rel); budget.exceeded.append({"sha256": sha, "path": rel, "limit": "max_seconds"}); continue
        except OSError:
            unreadable.append(rel); continue
        if h.hexdigest() == sha:
            out = {"path": str(p), "raw": b, "doc": d}
            if budget is not None:
                budget.cache[sha] = out
            return out
        bad.append(rel)
    out = {"path": None, "raw": None, "doc": d, "bytes_differ": bad, "missing": missing, "unreadable": unreadable, "not_checked_limit": limited, "outside_root": outside}
    if budget is not None:
        budget.cache[sha] = out
    return out


def source_state(op: dict | None) -> str:
    """The typed state of an open_verified() result: VERIFIED, NO_DOCUMENT (no archive record), NOT_CHECKED_LIMIT, SOURCE_UNREADABLE,
    SOURCE_CHANGED (bytes differ from the pinned hash) or SOURCE_MISSING (no readable file at any recorded path)."""
    if op is None:
        return "NO_DOCUMENT"
    if op.get("raw") is not None:
        return "VERIFIED"
    if op.get("not_checked_limit"):
        return "NOT_CHECKED_LIMIT"
    if op.get("unreadable"):
        return "SOURCE_UNREADABLE"
    if op.get("bytes_differ"):
        return "SOURCE_CHANGED"
    return "SOURCE_MISSING"


def snapshots(desk_root, url: str) -> list:
    """Indexed versions of `url`, one per content hash, each with its retrieval events. Bytes are verified when opened, not here."""
    idx = load(desk_root)
    out = []
    for sha, evs in sorted(((idx or {}).get("_by_url", {}).get(url) or {}).items()):
        d = idx["documents"][sha]; pub = next((p for p in d["publication"] if p.get("published_at_status") == "OBSERVED"), None)
        times = sorted(str(e["retrieved_at"]) for e in evs if e.get("retrieved_at"))
        out.append({"sha256": sha, "retrieved_at": times[0] if times else None, "retrieval_events": len(evs), "available_at": pub["published_at"] if pub else None, "bytes": d["bytes"], "indexed": True})
    return out


def _collect(o, path, out):
    if isinstance(o, dict):
        if o.get("fact_id") or (o.get("quote") and "url" in o):
            out.append({"path": path, "fact_id": o.get("fact_id"), "url": o.get("url"), "quote": o.get("quote"), "value": o.get("value"), "unit": o.get("unit"), "date": o.get("date"), "available_at": o.get("available_at"), "status": o.get("status")})
        for k, v in o.items():
            _collect(v, f"{path}.{k}" if path else k, out)
    elif isinstance(o, list):
        for i, v in enumerate(o):
            _collect(v, f"{path}[{i}]", out)


def case_citations(case: dict) -> list:
    """Every passage citation in a stored case, by JSON path. Plain document-list entries are returned with quote None."""
    out: list = []
    _collect({k: v for k, v in case.items() if k not in ("corrections", "revision")}, "", out)
    for i, s in enumerate(case.get("sources") or []):
        out.append({"path": f"sources[{i}]", "fact_id": None, "url": s.get("url"), "quote": None, "value": None, "unit": None, "date": s.get("date"), "available_at": s.get("available_at"), "status": "DOCUMENT_LIST_ENTRY"})
    return out
