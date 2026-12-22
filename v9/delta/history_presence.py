"""R03-40 wa (R0340-HIST-01, closes R0339-LIM-01 where the workspace itself holds the evidence): a saved history that is gone must not read
as an empty one when surviving records of this workspace show that it held saved records, and the next save must not silently start a
replacement file that hides the loss.

What counts as evidence (only what the product itself writes, and only from a record that could not have been written unless the history
held the referenced record at that time):
  * an interrupted-save copy beside the journal (`<journal>.interrupted-<stamp>-<offset>[-<digest>]`, written by jsonl_tail.quarantine and
    by the R03-14 research store): it is only ever made from an existing journal, and its offset is the number of bytes of saved records
    the journal held then; an offset of 0 says nothing was saved before, so it is not evidence of a history;
  * records of OTHER journals that the product writes only after reading the referenced record (per store: thesis_refs and research_refs below);
  * for the scenario journals: a saved version N > 1, a duplicate's parent or a migration's source version, which the store writes only
    after reading the earlier version from one of its three journals.
Lock files, empty folders, content-addressed case files and references that a page can write without reading the target are NOT evidence:
they can exist without any saved record (see STORE_INVENTORY.json, R03-40 wa).

Outcome, decided after the store has read its own file:
  * no evidence → exactly as before (a first use reads as an empty history; the first save creates the file);
  * the file is absent and evidence exists → HISTORY_MISSING (nothing read in its place, nothing saved);
  * the file is present but lacks what the evidence shows it held (fewer bytes than an interrupted-save offset, or a referenced record is
    not in it, e.g. an empty or older copy was put back) → HISTORY_INCOMPLETE (nothing read as complete, nothing saved).
The supported recovery is to put the complete file back from a copy. Nothing here writes, moves, repairs or creates a file, and no marker
or new saved format is introduced. Evidence is read leniently (an unreadable line of another journal is simply not evidence) and never
changes how that other journal is read by its own store."""
from __future__ import annotations

import contextlib
import hashlib
import json
import os
import pathlib
import re
import stat
import threading

from v9.delta.contracts import DeltaRefusal

MISSING, INCOMPLETE = "HISTORY_MISSING", "HISTORY_INCOMPLETE"
MARKER_MISSING = "HISTORY_MARKER_MISSING"        # R03-52 xr: research.head.json / research.identity.json of a research-record/2 history lost
MAX_EVIDENCE_BYTES = 64 * 1024 * 1024
_Q = re.compile(r"^(?P<name>.+)\.interrupted-(?P<stamp>\d{4}-?\d{2}-?\d{2}T\d{6}Z)-(?P<off>\d+)(?:-(?P<h>[0-9a-f]{12}))?(?:-(?P<n>\d+))?$")
_cache: dict = {}


class NotRegularFile(OSError):
    """R03-43 xf4 (IR43-S4-01): the path is not a regular file (a named pipe, device or socket, also through a symbolic link); it was not read."""


def read_regular(path, limit: int | None = None) -> bytes:
    """R03-43 xf4 (IR43-S4-01): the ONE way a history, an interrupted-save copy, a restart acknowledgement or another journal read for evidence
    is opened. Only a regular file is read (allow-list): the target is checked with stat before opening, the file is opened non-blocking (a named
    pipe swapped in after the check does not block the open) and the open descriptor is checked again with fstat before any byte is read.
    Anything else raises NotRegularFile (an OSError: every caller already treats an unreadable file as unreadable, never as empty history)."""
    p = os.fspath(path)
    if not stat.S_ISREG(os.stat(p).st_mode):
        raise NotRegularFile(f"not a regular file: {pathlib.Path(p).name}")
    fd = os.open(p, os.O_RDONLY | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_NOCTTY", 0))
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise NotRegularFile(f"not a regular file: {pathlib.Path(p).name}")
        fh = os.fdopen(fd, "rb"); fd = None
        with fh:
            return fh.read() if limit is None else fh.read(limit)
    finally:
        if fd is not None:
            os.close(fd)


def label(path) -> str:
    """The journal named by its folder and file only (never a private absolute path)."""
    p = pathlib.Path(path)
    return f"{p.parent.name}/{p.name}"


def interrupted_copies(path) -> list[dict]:
    """Interrupted-save copies beside `path` that show it held saved records (offset > 0; a digest in the name must match the content)."""
    p = pathlib.Path(path); out = []
    try:
        names = os.listdir(p.parent)
    except PermissionError:
        raise
    except OSError:
        return []
    for n in sorted(names):
        m = _Q.match(n)
        if not m or m.group("name") != p.name or int(m.group("off")) <= 0:
            continue
        q = p.parent / n
        try:
            if not q.is_file() or q.is_symlink():
                continue
            if m.group("h") and hashlib.sha256(read_regular(q)).hexdigest()[:12] != m.group("h"):
                continue
        except PermissionError:
            raise                                                        # cannot tell: typed RECORD_ACCESS_DENIED, never "no evidence"
        except OSError:
            continue
        out.append({"kind": "INTERRUPTED_COPY", "file": label(q), "bytes": int(m.group("off"))})
    return out


def lenient(path) -> list[dict]:
    """Record objects of another journal for evidence only: unreadable lines and a torn tail give no evidence. A file that exists but this
    account may not read is NOT taken as 'no evidence' (that would let a deleted history read as empty): PermissionError propagates, a typed
    RECORD_ACCESS_DENIED page, and nothing is written."""
    p = pathlib.Path(path)
    try:
        if not p.is_file() or p.stat().st_size > MAX_EVIDENCE_BYTES:
            return []
        raw = read_regular(p)
    except PermissionError:
        raise
    except OSError:
        return []
    out = []
    for line in raw.split(b"\n"):
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if isinstance(r, dict):
            out.append(r)
    return out


def _stat(p) -> tuple:
    """The identity of one input of a cached decision. R03-43 xc (R0342-WB-05): size and modification time alone missed a change of access
    rights (chmod changes neither) and a file swapped for another of the same size and time (a rename keeps the moved file's mtime): the
    device, inode, mode and change time (ctime moves on chmod, rename and every write) are part of the key, so a cached answer is reused only
    for the same file in the same state. One os.stat per input, as before."""
    try:
        s = os.stat(p); return (str(p), s.st_size, s.st_mtime_ns, s.st_dev, s.st_ino, s.st_mode, s.st_ctime_ns)
    except OSError as exc:
        return (str(p), None, None, type(exc).__name__)


def _cached(key, fn):
    hit = _cache.get(key[0])
    if hit and hit[0] == key:
        return hit[1]
    v = fn(); _cache[key[0]] = (key, v)
    if len(_cache) > 256:
        _cache.pop(next(iter(_cache)))
    return v


# ---------------------------------------------------------------- references written only after reading the referenced record
def _get(d, *ks):
    for k in ks:
        d = d.get(k) if isinstance(d, dict) else None
    return d


def thesis_refs(theses_root) -> list[dict]:
    """(thesis_id, spec_digest) pairs that other journals recorded from a thesis version they had just read (theses/theses.jsonl):
    change cards (changes.intake/card read both versions), stress requests (stress_view.save reads the version), draft review actions and
    draft review scenarios (review_ws read the version with ThesisStore.get)."""
    root = pathlib.Path(theses_root); desk = root.parent; out = []
    srcs = ((desk / "changes" / "cards.jsonl", lambda r: [(_get(r, "card", "thesis_id"), _get(r, "card", side, "spec_digest")) for side in ("old", "new")]),
            (root / "stress" / "requests.jsonl", lambda r: [(_get(r, "request", "thesis_id"), _get(r, "request", "spec_digest"))]),
            (desk / "review" / "drafts.jsonl", lambda r: [((r.get("item_id") or "").split(":", 1)[0] or None, r.get("spec_digest"))]),
            (desk / "review" / "scenarios.jsonl", lambda r: [(_get(r, "thesis", "id"), _get(r, "thesis", "spec_digest"))]))
    for f, fn in srcs:
        n = 0; pairs = set()
        for r in lenient(f):
            for tid, dg in fn(r):
                if isinstance(tid, str) and tid and (dg is None or isinstance(dg, str)):
                    pairs.add((tid, dg)); n += 1
        if pairs:
            out.append({"kind": "REFERENCE", "file": label(f), "records": n, "refs": sorted(pairs, key=lambda x: (x[0], x[1] or ""))})
    return out


def research_refs(review_root) -> list[dict]:
    """(record id, revision) pairs that content decisions recorded from a research NOTE they had just read (content_review.payload reads it
    with ResearchStore.get and binds its revision and draft digest; review/content_decisions.jsonl)."""
    f = pathlib.Path(review_root) / "content_decisions.jsonl"; pairs = set(); n = 0
    for r in lenient(f):
        if isinstance(r.get("item"), str) and isinstance(r.get("revision"), int):
            pairs.add((r["item"], r["revision"])); n += 1
    return [{"kind": "REFERENCE", "file": label(f), "records": n, "refs": sorted(pairs)}] if pairs else []


def scenario_self_refs(records: list[dict]) -> list[tuple]:
    """(scenario_id, version) pairs that the saved scenario records show were saved before them (scenarios/*.jsonl, read together)."""
    need = set()
    for r in records:
        sid, v = r.get("scenario_id"), r.get("version")
        if isinstance(sid, str) and isinstance(v, int) and v > 1:
            need.update((sid, k) for k in range(1, v))
        p = r.get("parent")
        if isinstance(p, dict) and isinstance(p.get("scenario_id"), str) and isinstance(p.get("version"), int):
            need.add((p["scenario_id"], p["version"]))
        mg = r.get("migration")
        if isinstance(mg, dict) and isinstance(mg.get("from_version"), int) and isinstance(sid, str):
            need.add((sid, mg["from_version"]))
    return sorted(need)


# ---------------------------------------------------------------- the decision
RESTART_SCHEMA = "yuclaw.history-restart/1"


def _keys(ev: list[dict]) -> list[list]:
    """The evidence as canonical keys (what an acknowledgement records and is compared with)."""
    out = []
    for e in ev:
        if e["kind"] in ("INTERRUPTED_COPY", "RESTART", "HEAD", "MARKER"):
            out.append([e["kind"], e["file"], e["bytes"]])
        else:
            out.append([e["kind"], e["file"], sorted([list(x) for x in e.get("unmet") or []], key=lambda x: json.dumps(x))])
    return sorted(out, key=lambda x: json.dumps(x))


def atoms(keys) -> set:
    """IR40-01: evidence keys split into single pieces (one interrupted-save copy, one restart, ONE unmet reference), so that a restart covers
    any part of what it recorded (a reference met again by a put-back record no longer counts) and nothing it did not record."""
    out = set()
    for k in keys or []:
        if not isinstance(k, list) or len(k) != 3:
            continue
        if k[0] in ("INTERRUPTED_COPY", "RESTART", "HEAD", "MARKER"):
            out.add(json.dumps(k))
        elif isinstance(k[2], list):
            out.update(json.dumps([k[0], k[1], r]) for r in k[2])
    return out


def evidence_digest(ev: list[dict]) -> str:
    return hashlib.sha256(json.dumps(_keys(ev), sort_keys=True).encode()).hexdigest()


def ack_base(path) -> str:
    return pathlib.Path(path).name.replace("*", "_all")


def ack_files(path) -> list[pathlib.Path]:
    p = pathlib.Path(path); pre = ack_base(p) + ".history-restart-"; out = []
    for n in _ls(p.parent):
        if n.startswith(pre) and n.endswith(".json") and n[len(pre):-5].isdecimal():
            out.append((int(n[len(pre):-5]), p.parent / n))
    return [x for _, x in sorted(out)]


def read_ack(f) -> dict:
    """An acknowledgement as recorded, or {"state": "UNREADABLE"|"UNSUPPORTED"} (never an authorisation then)."""
    try:
        a = json.loads(read_regular(f).decode("utf-8"))
    except PermissionError:
        raise
    except (OSError, ValueError):
        return {"state": "UNREADABLE", "file": pathlib.Path(f).name}
    if not isinstance(a, dict):
        return {"state": "UNREADABLE", "file": pathlib.Path(f).name}
    from v9.delta.contracts import later_version
    if later_version("history-restart", a.get("schema")):
        return {"state": "UNSUPPORTED", "file": pathlib.Path(f).name, "schema": a.get("schema")}
    if (a.get("schema") != RESTART_SCHEMA or not all(isinstance(a.get(k), str) for k in ("journal", "evidence_digest", "restarted_at")) or not isinstance(a.get("evidence"), list)
            or not isinstance(a.get("present_at_restart"), dict)):
        return {"state": "UNREADABLE", "file": pathlib.Path(f).name}
    return dict(a, state="RECORDED", file=pathlib.Path(f).name)


SCENARIO_JOURNALS = ("scenarios.jsonl", "scenarios_exact.jsonl", "scenarios_typed.jsonl")


def whole_lines(b: bytes) -> bytes:
    """The whole saved lines of a journal's bytes (an interrupted last line is not a saved record and may be moved aside later)."""
    i = b.rfind(b"\n")
    return b[:i + 1] if i >= 0 else b""


def present(p) -> dict:
    """What a journal holds now, as an acknowledgement records it (IR40-01: the restart is bound to these bytes, never to record times)."""
    p = pathlib.Path(p)
    if "*" in p.name:
        return {"journals": {n: present(p.parent / n) for n in SCENARIO_JOURNALS}}
    if not p.exists():
        return {"exists": False}
    b = read_regular(p); w = whole_lines(b)
    return {"exists": True, "bytes": len(b), "sha256": hashlib.sha256(b).hexdigest(), "lines_bytes": len(w), "lines_sha256": hashlib.sha256(w).hexdigest()}


def recorded_bytes(pr) -> int:
    """Bytes of whole saved lines the journal held at the restart (0 when it was absent or held none)."""
    if not isinstance(pr, dict):
        return 0
    if isinstance(pr.get("journals"), dict):
        return sum(recorded_bytes(v) for n, v in pr["journals"].items() if n in SCENARIO_JOURNALS)
    n = pr.get("lines_bytes")
    return n if pr.get("exists") is True and isinstance(n, int) and n > 0 else 0


def continues(pr, p) -> bool:
    """The journal still starts with the whole lines it held at the restart (a journal absent or empty then is continued by anything)."""
    p = pathlib.Path(p)
    if isinstance(pr.get("journals"), dict):
        return all(continues(v, p.parent / n) for n, v in pr["journals"].items() if n in SCENARIO_JOURNALS and isinstance(v, dict))
    n = recorded_bytes(pr)
    if not n:
        return True
    try:
        b = read_regular(p, n)
    except PermissionError:
        raise
    except OSError:
        return False
    return len(b) == n and hashlib.sha256(b).hexdigest() == pr.get("lines_sha256")


_tl = threading.local()


def _key(p) -> str:
    return os.path.abspath(str(p))


def acks(path, journals=None) -> list[dict]:
    """Every acknowledgement of `path` with the state its own file and the journal's bytes give (no other input, nothing cached):
      RECORDED   in effect: the journal still starts with the whole lines it held at the restart;
      REPLACED   the journal no longer holds those lines (deleted or replaced afterwards): the restart authorises nothing, and when the
                 journal held saved records then, the acknowledgement is itself evidence of the later loss (question 1);
      UNREADABLE / UNSUPPORTED never authorise (FX question (b): an acknowledgement that says the journal existed but lacks the recorded
                 whole-line bytes, as the 44eafc52 build wrote them, is UNREADABLE: the history stays refused with its typed reason).
    Whether a RECORDED restart is still needed (SUPERSEDED for the page) is decided by evaluate(), never by record times or by single record
    identities that a new save can reproduce (FX-02, FX-03)."""
    p = pathlib.Path(path); out = []
    for f in ack_files(p):
        a = read_ack(f)
        if a["state"] == "RECORDED":
            if not _complete(a["present_at_restart"]):
                a = {"state": "UNREADABLE", "file": a["file"], "journal": a.get("journal"), "restarted_at": a.get("restarted_at"), "reason": "PRESENT_AT_RESTART_INCOMPLETE"}
            elif not continues(a["present_at_restart"], p):
                a["state"] = "REPLACED"
        out.append(a)
    return out


def _complete(pr) -> bool:
    if isinstance(pr.get("journals"), dict):
        return all(isinstance(v, dict) and _complete(v) for n, v in pr["journals"].items() if n in SCENARIO_JOURNALS)
    if pr.get("exists") is False:
        return True
    return pr.get("exists") is True and isinstance(pr.get("lines_bytes"), int) and isinstance(pr.get("lines_sha256"), str)


def _refuse(code, path, ev: list[dict], extra: dict | None = None):
    e0 = ev[0]; more = len(ev) - 1
    if e0["kind"] == "INTERRUPTED_COPY":
        why = f"the interrupted-save copy {e0['file']} was moved aside from it after {e0['bytes']} bytes of saved records"
    elif e0["kind"] == "RESTART":
        why = f"the restart acknowledgement {e0['file']} records {e0['bytes']} bytes of saved records it held when it was restarted"
    elif e0["kind"] == "MARKER":
        why = f"{e0['file']}, which binds its {e0['bytes']} bytes of saved records to this workspace, is missing"
    elif e0["kind"] == "HEAD":
        why = f"its head {e0['file']} records {e0['bytes']} bytes of saved records"
    elif e0["kind"] == "SELF":
        why = f"records in {e0['file']} continue {e0['records']} scenario version(s) it no longer holds"
    else:
        why = f"{e0['records']} record(s) in {e0['file']} refer to saved records it held"
    tail = f" (and {more} more piece(s) of evidence)" if more else ""
    if code == MARKER_MISSING:
        exc = DeltaRefusal(MARKER_MISSING, f"{label(path)} cannot be shown to be complete: {why}{tail}; the file was not changed and not read, and nothing was saved; restore the whole review folder from a backup, or start a new history after confirming")
    elif code == MISSING:
        exc = DeltaRefusal(MISSING, f"{label(path)} is missing although {why}{tail}; it was not read as an empty history and nothing was saved; restore the file from a copy, then try again")
    else:
        exc = DeltaRefusal(INCOMPLETE, f"{label(path)} lacks saved records although {why}{tail}; it was not read as complete and nothing was saved; restore the complete file from a copy, then try again")
    exc.history = dict({"journal": label(path), "state": code, "evidence": [dict(e, refs=None) for e in ev], "evidence_keys": _keys(ev), "evidence_digest": evidence_digest(ev)}, **(extra or {}))
    raise exc


# ---------------------------------------------------------------- one history = one family of journals (RS-01..03, third internal review)
THESES, RESEARCH, SCENARIOS, SINGLE = "THESES", "RESEARCH", "SCENARIOS", "SINGLE"


def family(path) -> dict:
    """The history a journal belongs to: {kind, path (the name acknowledgements and refusals use), journals}. The three scenario journals are
    ONE history named scenarios/scenarios*.jsonl, whichever of them a call starts from (RS-01, RS-02)."""
    p = pathlib.Path(path)
    if "*" in p.name or (p.name in SCENARIO_JOURNALS and not (p.name == "scenarios.jsonl" and p.parent.name == "review")):
        fp = p.parent / "scenarios*.jsonl"
        return {"kind": SCENARIOS, "path": fp, "journals": [p.parent / n for n in SCENARIO_JOURNALS]}
    if p.name == "theses.jsonl" and p.parent.name == "theses":
        return {"kind": THESES, "path": p, "journals": [p]}
    if p.name == "research.jsonl" and p.parent.name == "review":
        return {"kind": RESEARCH, "path": p, "journals": [p]}
    return {"kind": SINGLE, "path": p, "journals": [p]}


def _journal_records(p) -> list[dict]:
    """The records of a journal of the history itself, read as its store reads them for identities (no size cap: a large journal is not
    'empty'); a torn tail and unreadable lines carry no identity (the store itself refuses a damaged committed line)."""
    p = pathlib.Path(p)
    try:
        if not p.is_file():
            return []
        raw = read_regular(p)
    except PermissionError:
        raise
    except OSError:
        return []
    out = []
    for line in raw.split(b"\n"):
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if isinstance(r, dict):
            out.append(r)
    return out


def _size(p) -> int:
    try:
        return p.stat().st_size
    except OSError:
        return 0


def _research_lost(path) -> bool:
    from v9.delta import research as R                                    # lazy: research imports this module
    try:
        return R.lost_records(pathlib.Path(path).parent, read_regular(path))
    except (OSError, DeltaRefusal):
        return False


def research_head_bytes(path) -> int:
    """R03-52 xr: bytes recorded by review/research.head.json beside a research journal; 0 when absent or unreadable (the store's own read
    refuses an unreadable head as JOURNAL_DAMAGED)."""
    h = pathlib.Path(path).parent / "research.head.json"
    try:
        o = json.loads(read_regular(h, 65536).decode("utf-8"))
    except (OSError, ValueError, UnicodeDecodeError, DeltaRefusal):
        return 0
    b = o.get("bytes") if isinstance(o, dict) and o.get("schema") == "yuclaw.research-head/1" else None
    return b if isinstance(b, int) and b > 0 else 0


def _evidence(fam: dict) -> tuple[list[dict], bool]:
    """Every piece of evidence the history's records do not satisfy, over ALL its journals and ALL kinds at once (RS-03: one stage)."""
    js = fam["journals"]; ev = []
    absent_all = not any(j.exists() for j in js)
    for j in js:
        absent = not j.exists()
        for q in interrupted_copies(j):
            if absent:
                ev.append(q)
            else:
                try:
                    if j.stat().st_size < q["bytes"]:
                        ev.append(q)
                except OSError:
                    pass
    if fam["kind"] in (THESES, RESEARCH, SCENARIOS):
        recs = [r for j in js for r in _journal_records(j)]
        if fam["kind"] == THESES:
            have_ = {(r.get("thesis_id"), r.get("spec_digest")) for r in recs}; ids = {x[0] for x in have_}
            have = lambda x: (tuple(x) in have_) if x[1] else (x[0] in ids)
            refs = thesis_refs(fam["path"].parent)
        elif fam["kind"] == RESEARCH:
            have_ = {(r.get("id"), r.get("revision")) for r in recs}
            have = lambda x: tuple(x) in have_
            refs = research_refs(fam["path"].parent)
        else:
            have_ = {(r.get("scenario_id"), r.get("version")) for r in recs}
            need = [x for x in scenario_self_refs(recs) if x not in have_]
            refs = [{"kind": "SELF", "file": label(fam["path"]), "records": len(need), "refs": need}] if need else []      # RS-02: keyed by the history,
            have = lambda x: tuple(x) in have_                                                                                # never by the journal holding records
        for e in refs:
            unmet = [x for x in e["refs"] if absent_all or not have(x)]
            if unmet:
                ev.append(dict(e, unmet=unmet))
    if fam["kind"] == RESEARCH:                                           # R03-52 xr (ENG-R0352-08), listed last: the research head (research-record/2) states the
        hb = research_head_bytes(fam["path"])                             # bytes saved; a file that holds fewer (emptied, cut back) or is absent has lost
        if hb and (absent_all or (_size(fam["path"]) < hb and _research_lost(fam["path"]))):   # records (a damaged file is the store's
            # JOURNAL_DAMAGED instead): same refusal and same restart as the other evidence
            ev.append({"kind": "HEAD", "file": label(fam["path"].parent / "research.head.json"), "bytes": hb})
        if not absent_all:                                                # R03-52 xr (lead follow-up): a lost marker file of a /2 history is evidence
            rv = fam["path"].parent                                       # too, so the owner restart applies (the head is never rebuilt from the journal)
            miss = [n for n in ("research.identity.json", "research.head.json") if not (rv / n).exists() and not (rv / n).is_symlink()]
            if miss:
                try:
                    b = read_regular(fam["path"])
                except (OSError, DeltaRefusal):
                    b = b""
                if b'"schema": "yuclaw.research-record/2"' in b:
                    ev.append({"kind": "MARKER", "file": label(rv / miss[0]), "bytes": len(whole_lines(b))})
    return ev, absent_all


def _evaluate(fam: dict, extra: list | None) -> dict:
    ev, absent = _evidence(fam)
    rec = acks(fam["path"], fam["journals"]) + [dict(a) for a in extra or []]
    for a in rec:
        if a["state"] == "RECORDED" and a.get("in_memory"):
            if not _complete(a["present_at_restart"]):
                a["state"] = "UNREADABLE"
            elif not continues(a["present_at_restart"], fam["path"]):
                a["state"] = "REPLACED"
    for a in rec:
        if a["state"] == "REPLACED" and recorded_bytes(a["present_at_restart"]):
            ev.append({"kind": "RESTART", "file": label(fam["path"].parent / a["file"]), "bytes": recorded_bytes(a["present_at_restart"])})
    need = atoms(_keys(ev)); cover = None
    if ev:
        cover = next((a for a in reversed(rec) if a["state"] == "RECORDED" and need <= atoms(a["evidence"])), None)
    shown = [dict(a, state="SUPERSEDED") if (a["state"] == "RECORDED" and not ev) else a for a in rec]
    return {"family": label(fam["path"]), "path": fam["path"], "journals": fam["journals"], "evidence": ev, "absent": absent,
            "code": MISSING if absent else (MARKER_MISSING if ev and all(e["kind"] == "MARKER" for e in ev) else INCOMPLETE), "acknowledgements": shown, "covered_by": cover}


def evaluate(path) -> dict:
    """THE decision on a history (RS-01..03): every journal of its family, every kind of evidence, every acknowledgement, in one pass. The store
    read (decide), the restart preview, its dry run and the notices all use it. Reads only. A dry run adds an in-memory acknowledgement
    (dry_run()); it is never cached."""
    fam = family(path); extra = getattr(_tl, "extra", None)
    if extra:
        return _evaluate(fam, extra)
    jdir = fam["path"].parent
    names = tuple(sorted(n for n in _ls(jdir) if ".interrupted-" in n or ".history-restart-" in n))
    deps = [_stat(j) for j in fam["journals"]] + [_stat(jdir / n) for n in names]
    if fam["kind"] == THESES:
        d = jdir.parent; deps += [_stat(x) for x in (d / "changes" / "cards.jsonl", jdir / "stress" / "requests.jsonl", d / "review" / "drafts.jsonl", d / "review" / "scenarios.jsonl")]
    elif fam["kind"] == RESEARCH:
        deps.append(_stat(jdir / "content_decisions.jsonl"))
        deps += [_stat(jdir / "research.head.json"), _stat(jdir / "research.identity.json")]      # R03-52 xr: HEAD and MARKER evidence
    return _cached(("history:" + _key(fam["path"]), names, tuple(deps)), lambda: _evaluate(fam, None))


def history_of(r: dict) -> dict:
    ev = r["evidence"]
    return {"journal": r["family"], "state": r["code"], "evidence": [dict(e, refs=None) for e in ev], "evidence_keys": _keys(ev), "evidence_digest": evidence_digest(ev),
            "acknowledgements": [{k: a.get(k) for k in ("file", "state", "restarted_at")} for a in r["acknowledgements"]]}


def decide(path) -> dict:
    """Refuse (typed HISTORY_MISSING / HISTORY_INCOMPLETE, the whole history's evidence) unless every piece of evidence is covered by a
    restart in effect."""
    r = evaluate(path)
    if r["evidence"] and r["covered_by"] is None:
        _refuse(r["code"], r["path"], r["evidence"], {"acknowledgements": history_of(r)["acknowledgements"]})
    return r


@contextlib.contextmanager
def dry_run(ack: dict):
    """The store's own read, as if `ack` (not written) were recorded beside the journal."""
    prev = getattr(_tl, "extra", None); _tl.extra = (prev or []) + [dict(ack, state="RECORDED", in_memory=True, file=ack.get("file") or "(not written)")]
    try:
        yield
    finally:
        _tl.extra = prev


def check(path, **_ignored) -> None:
    decide(path)


def check_thesis(path, records=None) -> None:
    decide(path)


def check_research(path, records=None) -> None:
    decide(path)


def check_scenarios(paths: list, records_by_path=None) -> None:
    decide(pathlib.Path(paths[0]).parent / "scenarios*.jsonl")


def _ls(d) -> list:
    try:
        return os.listdir(d)
    except OSError:
        return []
