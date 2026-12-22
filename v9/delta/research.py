"""One append-only store for the V10 R03-11 draft research records (correction proposals, evidence-priority analyses,
comparison boards, source-binding proposals, workbook mappings, review sessions): desk/review/research.jsonl.

A record is research data. `is_owner_decision` is always false and the store refuses a record that claims otherwise or that
carries authority-like fields; it never touches a case, a fact, a notebook, a workbook or an approval. A change is a NEW
revision (parent_revision) and never rewrites an earlier one; replacing a draft with another draft names it (`supersedes`),
so history stays inspectable while default views list only the current actionable drafts.

Isolation: operations that demonstrate applying a correction or a binding need a workspace marked with
ISOLATED_WORKSPACE.json. The real desk has no marker, so they cannot run there by accident. The marker conveys no authority
over anything else in that workspace."""
from __future__ import annotations

import fcntl
import json
import pathlib

from v9.delta import workspace as w
from v9.delta.contracts import DeltaRefusal
from v9.delta.store import now_ts

SCHEMA = "yuclaw.research-record/1"
# R03-52 xr (ENG-R0352-08, closes the R0348:W-J-01 remainder): a research history copied from another workspace, emptied, cut back to an
# earlier line or with a changed byte inside a well-formed line read silently (only a changed record digest was caught, R03-51). New
# records are written in a NEW versioned format; records already saved read exactly as before.
#   research-record/2  the /1 fields plus "chain": {"workspace": <this workspace's research identity>, "seq": n, "prev": sha256 of every
#                      byte of the file before this line}. The record digest is computed as for /1 (the chain is inside it).
#   research.identity.json  written once, by the first /2 save: {"schema", "workspace"}.
#   research.head.json      rewritten atomically after every /2 save: the byte length and sha256 of the whole file, the record count.
# On read: a /2 line whose chain names another workspace -> HISTORY_OTHER_WORKSPACE; whose prev does not match the bytes before it, or a
# /1 line after a /2 line -> JOURNAL_DAMAGED; a file shorter than the head (emptied or cut back) or missing while the head or the identity
# exists -> HISTORY_INCOMPLETE / HISTORY_MISSING; the head's bytes changed -> JOURNAL_DAMAGED. A file of /1 records only, with no
# identity and no head, reads exactly as before (its limits are unchanged until the first /2 save, whose chain then covers every byte).
SCHEMA_V2 = "yuclaw.research-record/2"
SCHEMAS = (SCHEMA, SCHEMA_V2)
IDENTITY_SCHEMA, HEAD_SCHEMA = "yuclaw.research-identity/1", "yuclaw.research-head/1"
KINDS = ("CORRECTION", "PRIORITY", "BOARD", "BINDING", "WB_MAPPING", "SOURCE_REQUEST", "REVIEW_SESSION", "NOTE", "RECONCILIATION", "PROJECT", "BRIDGE", "SCHEDULE", "FRONTIER", "WORKPLAN", "BATCH", "CONFLICT_NOTE", "WB_RETURN", "CHECKPOINT", "TEMPLATE", "FINANCING", "FIN_COMPARISON", "CONTEXT_BINDING", "SUPPORT_PACKET", "WITNESS", "FUNDING_PLAN", "CITATION_CONTEXT", "FORK_TXN", "SOURCE_REVISION", "REVISION_TXN", "SENSITIVITY", "ETF_HOLDINGS", "COMPANY_LINK", "FUNDING_EXPORT")
PREFIX = {"FUNDING_EXPORT": "FE", "ETF_HOLDINGS": "EH", "COMPANY_LINK": "CL", "SOURCE_REVISION": "SV", "REVISION_TXN": "VX", "SENSITIVITY": "SN", "FUNDING_PLAN": "FP", "CITATION_CONTEXT": "CC", "FORK_TXN": "FX","CORRECTION": "CP", "PRIORITY": "EP", "BOARD": "RB", "BINDING": "BP", "WB_MAPPING": "WM", "SOURCE_REQUEST": "SQ", "REVIEW_SESSION": "RS", "NOTE": "NT", "RECONCILIATION": "RC", "PROJECT": "PJ", "BRIDGE": "BR", "SCHEDULE": "SD", "FRONTIER": "FT", "WORKPLAN": "WP", "BATCH": "BA", "CONFLICT_NOTE": "CN", "WB_RETURN": "WR", "CHECKPOINT": "CK", "TEMPLATE": "TP", "FINANCING": "FA", "FIN_COMPARISON": "FC", "CONTEXT_BINDING": "CB", "SUPPORT_PACKET": "SP", "WITNESS": "WT"}
ISOLATION_MARKER = "ISOLATED_WORKSPACE.json"
AUTHORITY_KEYS = ("authentication", "op_id", "confirmation", "confirmation_code", "approval_id", "approved", "owner_approved", "csrf", "authority_token", "is_owner_decision")
MAX_BODY_BYTES = 2_000_000


def is_isolated(desk_root) -> bool:
    return (pathlib.Path(desk_root) / ISOLATION_MARKER).is_file()


def mark_isolated(desk_root, purpose: str) -> pathlib.Path:
    """For demonstrations and tests only: labels a COPY of a desk so that draft applications may run in it."""
    p = pathlib.Path(desk_root) / ISOLATION_MARKER
    p.write_text(json.dumps({"schema": "yuclaw.isolated-workspace/1", "purpose": purpose, "real_desk": False}, indent=1) + "\n")
    return p


def require_isolated(desk_root, what: str):
    if not is_isolated(desk_root):
        raise DeltaRefusal("NOT_AN_ISOLATED_WORKSPACE", f"{what} runs only in a workspace marked {ISOLATION_MARKER}; this desk has no marker, so nothing was written")


def authority_fields(o, path="") -> list:
    """Paths of authority-like fields carrying a truthy value. Data can never grant authority, so such a record is refused."""
    out = []
    if isinstance(o, dict):
        for k, v in o.items():
            if k in AUTHORITY_KEYS and v not in (None, False, "", [], {}):
                out.append(f"{path}.{k}" if path else k)
            out += authority_fields(v, f"{path}.{k}" if path else k)
    elif isinstance(o, list):
        for i, v in enumerate(o):
            out += authority_fields(v, f"{path}[{i}]")
    return out


def clean_text(v, n) -> str:
    """User text is stored as plain text (escaped on display), never interpreted as code, a fact or permission."""
    return "".join(ch for ch in str(v or "") if ch == "\n" or ch >= " ")[:n].strip()


def record_digest(rec: dict) -> str:
    """R03-51 lead (W-J-01): the digest save() writes (unchanged since R03-11): the canonical record without id, created_at and the digest.
    R03-52 xr: unchanged for research-record/2, whose "chain" is inside the digest (save() digests the record after the chain is set)."""
    return w.digest({k: v for k, v in rec.items() if k not in ("id", "created_at", "record_digest")})


def content_key(rec: dict) -> str:
    """R03-52 xr: the same save twice is one record whichever format holds the earlier copy (schema and chain left out)."""
    return w.digest({k: v for k, v in rec.items() if k not in ("id", "created_at", "record_digest", "chain", "schema")})


def _sha(b: bytes) -> str:
    import hashlib
    return hashlib.sha256(b).hexdigest()


def _line_starts(b: bytes) -> list:
    """Byte offset of every non-blank line, in the order jsonl_tail.records() returns them (a torn last line is not counted)."""
    out = []; pos = 0
    while pos < len(b):
        nl = b.find(b"\n", pos); end = len(b) if nl < 0 else nl
        if b[pos:end].decode("utf-8", "replace").rstrip("\r").strip():
            out.append(pos)
        if nl < 0:
            break
        pos = nl + 1
    return out


def head_view(head: dict, b: bytes, kept_aside=()):
    """R03-52 xr: (bytes, sha256, records) of the saved history the present bytes must start with; bytes -1 when the file holds fewer bytes
    than were saved. A last saved line that is cut or lost its newline is the interrupted-save case of R0339-WB-JOURNAL (its bytes are kept
    aside by the next save, as before): the comparison then stops before that line; once a save has moved that line's bytes aside the file
    may end exactly where the line began, but only with an interrupted-save copy at that offset (kept_aside). None when the head is unusable."""
    hb = head.get("bytes"); ls = head.get("last_start"); lp = head.get("last_prev"); n = head.get("records")
    if not isinstance(hb, int) or hb < 0 or not isinstance(n, int) or not isinstance(ls, int) or not isinstance(lp, str) or not 0 <= ls <= hb:
        return None
    if len(b) >= hb:
        return hb, head.get("sha256"), n
    if n and (len(b) > ls or (len(b) == ls and ls in kept_aside)) and _sha(b[:ls]) == lp:
        return ls, lp, n - 1
    return -1, None, n


def _kept_aside(journal) -> set:
    from v9.delta import history_presence as HP
    return {q["bytes"] for q in HP.interrupted_copies(pathlib.Path(journal))}


def lost_records(review_dir, b: bytes) -> bool:
    """R03-52 xr, for history_presence: the head shows saved records that the present (undamaged) bytes no longer hold."""
    try:
        head = json.loads((pathlib.Path(review_dir) / "research.head.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    hv = head_view(head, b, _kept_aside(pathlib.Path(review_dir) / "research.jsonl")) if isinstance(head, dict) and head.get("schema") == HEAD_SCHEMA else None
    base = head.get("base", 0) if isinstance(head, dict) and isinstance(head.get("base", 0), int) else 0
    return bool(hv and hv[0] < 0 and prefix_intact(review_dir, b, base))


def prefix_intact(review_dir, b: bytes, base: int = 0) -> bool:
    """R03-52 xr: True when the bytes are an undamaged earlier state of this workspace's research-record/2 history (every whole line reads,
    matches its digest, and each /2 line is bound to this workspace's identity with the sha256 of the bytes before it). Used to tell a
    history that LOST saved records (emptied, cut back: HISTORY_INCOMPLETE, restartable) from a damaged one (JOURNAL_DAMAGED)."""
    try:
        wid = json.loads((pathlib.Path(review_dir) / "research.identity.json").read_text(encoding="utf-8"))["workspace"]
    except (OSError, ValueError, KeyError, TypeError):
        return False
    import hashlib
    starts = _line_starts(b); h = hashlib.sha256(); pos = 0; seq = 0
    for i, st in enumerate(starts):
        end = b.find(b"\n", st); last = end < 0; end = len(b) if last else end
        try:
            r = json.loads(b[st:end].decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            if last and i == len(starts) - 1:
                break                                                     # a torn last line: the interrupted-save rules apply to it
            return False
        h.update(b[pos:st]); pos = st
        if not isinstance(r, dict) or r.get("record_digest") != record_digest(r):
            return False
        if st < base:                                                     # kept unread after an owner restart (bound by the head's sha256)
            continue
        if r.get("schema") == SCHEMA_V2:
            ch = r.get("chain") if isinstance(r.get("chain"), dict) else {}; seq += 1
            if ch.get("workspace") != wid or ch.get("prev") != h.hexdigest() or ch.get("seq") != seq:
                return False
        elif seq or base:
            return False
    return True


def _refuse(code, msg):
    return DeltaRefusal(code, msg + "; nothing was read as the saved history and nothing was written (keep the files as they are and restore the whole review folder from your backup)")


class ResearchStore:
    def __init__(self, desk_root):
        self.root = pathlib.Path(desk_root) / "review"; self.path = self.root / "research.jsonl"
        self.identity_path = self.root / "research.identity.json"; self.head_path = self.root / "research.head.json"

    def _json_file(self, p, schema):
        """A small marker file of this store, or None when absent; anything else is a typed refusal (never treated as absent)."""
        from v9.delta import history_presence as HP
        if not p.exists() and not p.is_symlink():
            return None
        try:
            o = json.loads(HP.read_regular(p, 65536).decode("utf-8"))
        except (OSError, ValueError, UnicodeDecodeError):
            raise _refuse("JOURNAL_DAMAGED", f"review/{p.name} cannot be read as this store's marker") from None
        if not isinstance(o, dict) or o.get("schema") != schema or not isinstance(o.get("workspace"), str):
            raise _refuse("JOURNAL_DAMAGED", f"review/{p.name} is not a {schema} record")
        return o

    def _verify_chain(self, recs: list) -> list:
        """R03-52 xr: workspace binding, byte chain and head of the /2 format (see SCHEMA_V2); returns the records of the history in use.
        /1-only histories without markers: unchanged. After an owner restart for a lost research.head.json / research.identity.json (lead
        follow-up) the bytes the journal held at the restart ("base", bound by the acknowledgement and then by the head) stay in the file
        unchanged and are not read; the records saved after them are the history (their chain still covers every byte before them)."""
        self._base, self._kept = 0, []
        ident = self._json_file(self.identity_path, IDENTITY_SCHEMA); head = self._json_file(self.head_path, HEAD_SCHEMA)
        v2 = [r for r in recs if r.get("schema") == SCHEMA_V2]
        if not (ident or head or v2):
            return recs
        from v9.delta import history_presence as HP
        restarted = None
        if ident is None or head is None:                                 # a marker file is lost: only an owner restart in effect lets this read
            cov = HP.evaluate(self.path)["covered_by"]
            if cov is None:
                lost = "review/research.identity.json" if ident is None else "review/research.head.json"
                raise _refuse("HISTORY_MARKER_MISSING", f"{lost} is missing, so review/research.jsonl cannot be shown to be complete")
            restarted = HP.recorded_bytes(cov.get("present_at_restart") or {}); head = None
        if not self.path.exists():
            if restarted is not None or HP.evaluate(self.path)["covered_by"] is not None:    # an owner restart in effect covers the lost file
                return []
            raise _refuse("HISTORY_MISSING", "review/research.jsonl is missing although this workspace's research identity shows saved records")
        wid = ident["workspace"] if ident else None
        if head and head["workspace"] != wid:
            raise _refuse("HISTORY_OTHER_WORKSPACE", "review/research.head.json belongs to another workspace's research history")
        b = HP.read_regular(self.path); starts = _line_starts(b)
        if len(starts) < len(recs):
            raise _refuse("JOURNAL_DAMAGED", "review/research.jsonl line count does not match its records")
        if restarted is not None:
            base, hb, hsha, hrec = restarted, restarted, None, None
        else:
            base = head.get("base", 0)
            hv = head_view(head, b, _kept_aside(self.path))
            if hv is None or not isinstance(base, int) or not 0 <= base <= head["bytes"]:
                raise _refuse("JOURNAL_DAMAGED", "review/research.head.json is not a usable head")
            hb, hsha, hrec = hv
        mine = [(n, r, st) for n, (r, st) in enumerate(zip(recs, starts), 1) if st >= base]
        for n, r, st in mine:                                             # another workspace's records are named first, whatever else differs
            if r.get("schema") == SCHEMA_V2 and (r.get("chain") if isinstance(r.get("chain"), dict) else {}).get("workspace") != wid:
                raise _refuse("HISTORY_OTHER_WORKSPACE", f"review/research.jsonl record line {n} was saved in another workspace's research history")
        if restarted is None and (hb < 0 or _sha(b[:hb]) != hsha):        # SHORT (fewer bytes than saved) or the saved bytes changed
            if HP.evaluate(self.path)["acknowledgements"] and prefix_intact(self.root, b, base):
                hb, hsha, hrec = 0, _sha(b""), 0                          # an owner restart, or the original put back after one (history_restart
            elif hb < 0:                                                  # documents both): the head was that of the other file; its chain is checked
                if prefix_intact(self.root, b, base):
                    raise _refuse("HISTORY_INCOMPLETE", f"review/research.jsonl holds {len(b)} bytes but its head shows {head['bytes']} were saved (emptied or an earlier copy put back)")
                raise _refuse("JOURNAL_DAMAGED", "review/research.jsonl is shorter than its head and its lines are not as they were saved")
            else:
                raise _refuse("JOURNAL_DAMAGED", "the saved bytes of review/research.jsonl no longer match its head")
        if restarted is not None and len(b) < base:
            raise _refuse("JOURNAL_DAMAGED", "review/research.jsonl no longer holds the bytes it held at its restart")
        import hashlib
        h = hashlib.sha256(); pos = 0; seen_v2 = 0
        for n, r, st in mine:
            h.update(b[pos:st]); pos = st
            if r.get("schema") == SCHEMA_V2:
                ch = r.get("chain") if isinstance(r.get("chain"), dict) else {}
                seen_v2 += 1
                if ch.get("prev") != h.hexdigest() or ch.get("seq") != seen_v2:
                    raise _refuse("JOURNAL_DAMAGED", f"review/research.jsonl record line {n} is not where it was saved (a line before it was changed, removed or moved)")
            elif seen_v2 or base:
                raise _refuse("JOURNAL_DAMAGED", f"review/research.jsonl record line {n} is in the earlier format after a record of the current format")
        if restarted is None:
            count_in_head = sum(1 for st in starts if st < hb)             # from the bytes read here (a save between the line read and this one
            if hrec != count_in_head:                                     # leaves the records read a verified prefix: never a false refusal)
                raise _refuse("JOURNAL_DAMAGED", "review/research.jsonl does not hold the records its head shows")
        self._base = base; self._kept = [r for r, st in zip(recs, starts) if st < base]
        return [r for _n, r, _st in mine]

    def _write_head(self, wid: str, base: int = 0) -> None:
        import os
        b = self.path.read_bytes(); st = _line_starts(b); last = st[-1] if st else 0
        tmp = self.root / f".research.head.{os.getpid()}.tmp"
        with open(tmp, "w") as f:
            f.write(json.dumps({"schema": HEAD_SCHEMA, "workspace": wid, "bytes": len(b), "sha256": _sha(b), "records": len(st), "last_start": last, "last_prev": _sha(b[:last])} | ({"base": base} if base else {}), sort_keys=True) + "\n"); f.flush(); os.fsync(f.fileno())
        os.replace(tmp, self.head_path)

    def _identity(self) -> str:
        import os, uuid
        ident = self._json_file(self.identity_path, IDENTITY_SCHEMA)
        if ident:
            return ident["workspace"]
        wid = uuid.uuid4().hex
        with open(self.identity_path, "x") as f:
            f.write(json.dumps({"schema": IDENTITY_SCHEMA, "workspace": wid}, sort_keys=True) + "\n"); f.flush(); os.fsync(f.fileno())
        return wid

    def interrupted_tail(self) -> dict | None:
        """R03-14: an append that was cut off leaves a last line with no newline that is not a whole record. It is reported, never read as a record."""
        if not self.path.exists():
            return None
        b = self.path.read_bytes()
        if not b or b.endswith(b"\n"):
            return None
        tail = b[b.rfind(b"\n") + 1:]
        try:
            json.loads(tail); return None
        except ValueError:
            return {"state": "INTERRUPTED_SAVE_DETECTED", "bytes": len(tail), "offset": len(b) - len(tail), "recovery": "the partial line is ignored; the next save moves it to a quarantine file beside the store and continues"}

    def records(self, kind=None) -> list[dict]:
        out = []
        from v9.delta import history_presence as HP
        if not self.path.exists():
            HP.check_research(self.path, None)                          # R0340-HIST-01: a deleted journal that other records show existed is not an empty one
        if self.path.exists():
            from v9.delta import jsonl_tail as JT
            for r in JT.records(self.path):          # R0338-IR-02 "\n" lines; R0339-WB-JOURNAL: an interrupted tail is cut on bytes (a write killed inside a
                if r.get("schema") not in SCHEMAS:   # multibyte character), any other unreadable line is JOURNAL_DAMAGED
                    raise DeltaRefusal("RESEARCH_SCHEMA", f"unsupported research record schema {r.get('schema')!r} (refused, not skipped)")
                if r.get("record_digest") != record_digest(r):   # R03-51 lead (W-J-01): a changed byte inside a well-formed line is damage, not a record
                    raise JT.damaged(self.path.name, len(out) + 1, "does not match the digest it was saved with")
                out.append(r)
            HP.check_research(self.path, out)                           # R0340-HIST-01: nor is a copy put back without the revisions other records cite
        out = self._verify_chain(out)                                   # R03-52 xr (ENG-R0352-08): copied, emptied, cut back or moved lines
        return [r for r in out if kind is None or r["kind"] == kind]

    def get(self, rid, revision=None) -> dict:
        rs = [r for r in self.records() if r["id"] == rid]
        if revision is not None:
            rs = [r for r in rs if r["revision"] == int(revision)]
        if not rs:
            raise DeltaRefusal("RESEARCH_UNKNOWN", f"no draft research record {rid}" + (f" revision {revision}" if revision is not None else ""))
        return rs[-1]

    def history(self, rid) -> list[dict]:
        return [r for r in self.records() if r["id"] == rid]

    def current(self, kind) -> list[dict]:
        """Latest revision of each record that no other record supersedes. R03-16: a record staged by a source-revision
        transaction is visible to normal readers only once that transaction is COMMITTED (staged or quarantined children never are)."""
        allr = self.records(); rs = [r for r in allr if r["kind"] == kind]; replaced = {r["supersedes"]["id"] for r in rs if r.get("supersedes")}
        committed = {r["body"].get("txn") for r in allr if r["kind"] == "REVISION_TXN" and r["body"].get("state") == "COMMITTED"}
        last = {}
        for r in rs:
            last[r["id"]] = r
        return [r for rid, r in last.items() if rid not in replaced and (not (r.get("body") or {}).get("revision_txn") or r["body"]["revision_txn"] in committed)]

    def staged(self) -> list[dict]:
        """Records staged by a revision transaction that has not committed (for recovery views only)."""
        allr = self.records(); committed = {r["body"].get("txn") for r in allr if r["kind"] == "REVISION_TXN" and r["body"].get("state") == "COMMITTED"}
        return [r for r in allr if (r.get("body") or {}).get("revision_txn") and r["body"]["revision_txn"] not in committed and r["kind"] != "REVISION_TXN"]

    def superseded(self, kind) -> list[dict]:
        rs = self.records(kind); replaced = {r["supersedes"]["id"] for r in rs if r.get("supersedes")}
        last = {}
        for r in rs:
            last[r["id"]] = r
        return [r for rid, r in last.items() if rid in replaced]

    def save(self, kind: str, body: dict, *, parent: dict | None = None, supersedes: dict | None = None, name: str = "") -> dict:
        if kind not in KINDS:
            raise DeltaRefusal("RESEARCH_KIND", f"unknown research record kind {kind!r}")
        bad = authority_fields(body)
        if bad:
            raise DeltaRefusal("RESEARCH_AUTHORITY_REFUSED", f"a draft research record cannot carry authority-like fields: {bad[:5]}")
        if len(json.dumps(body, ensure_ascii=False, default=str).encode()) > MAX_BODY_BYTES:
            raise DeltaRefusal("RESEARCH_TOO_LARGE", f"record body above {MAX_BODY_BYTES} bytes")
        rec = {"schema": SCHEMA_V2, "kind": kind, "id": parent["id"] if parent else f"{PREFIX[kind]}-NEW", "revision": parent["revision"] + 1 if parent else 1,
               "parent_revision": parent["revision"] if parent else None, "name": clean_text(name, 160), "supersedes": supersedes, "is_owner_decision": False, "body": body}
        rec["record_digest"] = w.digest({k: v for k, v in rec.items() if k != "id"})       # recomputed below once the /2 chain is set
        self.root.mkdir(parents=True, exist_ok=True)                        # R03-37: the folder is created by the first write, never by reading
        with open(self.root / ".research.lock", "a+") as fh:
            fcntl.flock(fh, fcntl.LOCK_EX)
            try:
                from v9.delta import jsonl_tail as JT
                if self.path.exists():
                    JT.records(self.path)                                # R0339-IR-03: interior damage is refused BEFORE the torn tail is moved aside: nothing is changed
                cut = self.interrupted_tail()
                if cut:                                                  # bounded recovery: keep the partial bytes aside, never silently delete them
                    from v9.delta import jsonl_tail as JT
                    b = self.path.read_bytes(); JT.quarantine(self.path, cut["offset"], b[cut["offset"]:], now_ts().replace(':', ''))      # R0338-IR-06: a name of its own
                    self.path.write_bytes(b[:cut["offset"]])
                old = self.records()
                from v9.delta import jsonl_tail as JT
                JT.seal(self.path)                                       # R0339-WB-JOURNAL: a whole last record without its newline is ended, never glued to this one
                key = content_key(rec); dup = next((r for r in old if content_key(r) == key), None)
                if dup:
                    return dup                                                   # the same save twice: one record
                if parent:
                    if any(r["id"] == parent["id"] and r["revision"] == rec["revision"] for r in old):
                        raise DeltaRefusal("RESEARCH_REVISION_EXISTS", f"{parent['id']} revision {rec['revision']} already exists: revise the latest revision")
                else:
                    from v9.delta import history_presence as HP     # IR40-01: never take an id that a surviving record cites (a restarted history
                    cited = [x[0] for e in HP.research_refs(self.path.parent) for x in e["refs"]]     # must not seem to hold the lost record)
                    used = [r["id"] for r in old + getattr(self, "_kept", []) if r.get("kind") == kind] + [c for c in cited if isinstance(c, str) and c.startswith(PREFIX[kind] + "-")]
                    n = 1 + max([int(x.split("-")[1]) for x in used if x.split("-")[1:2] and x.split("-")[1].isdecimal()] or [0]); rec["id"] = f"{PREFIX[kind]}-{n}"
                rec["created_at"] = now_ts()
                wid = self._identity(); before = self.path.read_bytes() if self.path.exists() else b""     # R03-52 xr: /2 chain
                rec["chain"] = {"workspace": wid, "seq": 1 + sum(1 for r in old if r.get("schema") == SCHEMA_V2), "prev": _sha(before)}
                rec["record_digest"] = record_digest(rec)                    # the documented canonical digest, chain included
                with open(self.path, "a") as f:
                    f.write(json.dumps(rec, sort_keys=True, ensure_ascii=False) + "\n")
                self._write_head(wid, getattr(self, "_base", 0))
                return rec
            finally:
                fcntl.flock(fh, fcntl.LOCK_UN)
