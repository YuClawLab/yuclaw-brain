"""DeltaStore — one append-only, digest-chained journal (`delta.jsonl`) for every delta record, with a file lock,
op_id idempotency, atomic durable appends and torn-tail recovery (the v8.workbench.store idiom, reduced to one writer).

Workspace roots: absolute, resolved, never inside the public repository tree (the tree that carries release_manifest.json
and pyproject.toml), never a symlink target outside itself. Customer material belongs in a private workspace.
"""
from __future__ import annotations

import contextlib
import fcntl
import json
import os
import pathlib
import re
import threading
import uuid
from datetime import datetime, timezone

from v3.receipts.contracts import canonical_json, digest
from v9.delta import contracts
from v9.delta.contracts import DeltaRefusal

JOURNAL = "delta.jsonl"
GENESIS = "0" * 64
_OP = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{7,127}$")


# Completed-action timestamps only (retrieval, observation, creation, decision, processing, withdrawal). Economic and
# contractual dates — periods, maturities, planned service dates, forecast years — are NOT checked and may lie in the future.
TIME_FIELDS = ("observed_at", "created_at", "decided_at", "started_at", "finished_at", "processed_at", "withdrawn_at", "retrieved_at", "audited_at")
TOLERANCE_SECONDS = 120


def future_timestamps(rec: dict, *, now: datetime | None = None) -> list[str]:
    now = now or datetime.now(timezone.utc); out = []
    for k in TIME_FIELDS:
        v = rec.get(k)
        if isinstance(v, str) and len(v) == 20 and v.endswith("Z"):
            try:
                t = datetime.strptime(v, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
            except ValueError:
                continue
            if (t - now).total_seconds() > TOLERANCE_SECONDS:
                out.append(f"{k}={v}")
    return out


def now_ts() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def new_op_id(prefix: str = "op") -> str:
    return f"{prefix}:{uuid.uuid4().hex}"


def _repo_markers(p: pathlib.Path) -> bool:
    return (p / "release_manifest.json").is_file() and (p / "pyproject.toml").is_file()


def public_tree_root(path) -> pathlib.Path | None:
    """The public repository root that contains `path`, if any (walks up, resolving symlinks first)."""
    p = pathlib.Path(path).resolve()
    for q in [p] + list(p.parents):
        if _repo_markers(q):
            return q
    return None


def validate_root(root) -> pathlib.Path:
    p = pathlib.Path(root)
    if not p.is_absolute():
        raise DeltaRefusal("WORKSPACE_PATH", "an absolute workspace path is required")
    rp = p.resolve()
    if any(part in ("..",) for part in p.parts):
        raise DeltaRefusal("WORKSPACE_PATH", "path traversal segments refused")
    pub = public_tree_root(rp)
    if pub is not None and "internal" not in rp.relative_to(pub).parts[:1]:
        raise DeltaRefusal("WORKSPACE_IN_PUBLIC_TREE", f"{rp} lies inside the public repository {pub}; private workspaces live outside it (or under internal/)")
    return rp


class DeltaStore:
    def __init__(self, root, *, create: bool = True):
        self.root = validate_root(root)
        if create:
            self.root.mkdir(parents=True, exist_ok=True, mode=0o700)
        elif not self.root.is_dir():
            raise DeltaRefusal("WORKSPACE_MISSING", str(self.root))
        self.log = self.root / JOURNAL
        self._lockfile = self.root / ".delta.lock"
        self._fd = None
        self._tlock = threading.RLock()                                 # R0340-INT-03: the web server shares this object between request threads

    # ------------------------------------------------------------ locking / raw
    @contextlib.contextmanager
    def _locked(self):
        with self._tlock:                                               # R0340-INT-03: re-entrant for the SAME thread only; another thread waits here
            if self._fd is not None:                                    # (it used to see this thread's lock as its own and append with the same
                yield; return                                           # prev_hash, forking the chain)
            self._fd = os.open(self._lockfile, os.O_RDWR | os.O_CREAT, 0o600)
            try:
                fcntl.flock(self._fd, fcntl.LOCK_EX)
                yield
            finally:
                with contextlib.suppress(OSError):
                    fcntl.flock(self._fd, fcntl.LOCK_UN); os.close(self._fd)
                self._fd = None

    def _raw(self) -> bytes:
        return self.log.read_bytes() if self.log.exists() else b""

    def load(self) -> dict:
        """Replays the chain. Returns {events, tip, torn_tail, problems}. A torn last line is reported, not silently dropped."""
        events = []; tip = GENESIS; torn = None; problems = []; off = 0
        raw = self._raw()
        for line in raw.split(b"\n"):
            if not line:
                off += 1; continue
            try:
                ev = json.loads(line)
            except ValueError:
                ev = None
            if ev is not None and not isinstance(ev, dict):                  # IR40-04: a whole JSON line that is not a record object ([1], 1, "x") is a
                problems.append({"offset": off, "problem": "CORRUPT_LINE"})   # damaged committed line (typed E_CHAIN), never an untyped error
                break
            try:
                if ev is None:
                    raise ValueError("not JSON")
                body = {k: v for k, v in ev.items() if k != "event_hash"}
                if ev.get("prev_hash") != tip or digest(body) != ev.get("event_hash"):
                    problems.append({"seq": ev.get("seq"), "problem": "CHAIN_BREAK"})
                    break
                events.append(ev); tip = ev["event_hash"]; off += len(line) + 1
            except (ValueError, KeyError):
                if off + len(line) >= len(raw):
                    torn = {"offset": off, "bytes": len(line)}
                else:
                    problems.append({"offset": off, "problem": "CORRUPT_LINE"})
                break
        return {"events": events, "tip": tip, "torn_tail": torn, "problems": problems}

    def recover(self) -> dict:
        with self._locked():
            st = self.load()
            if st["torn_tail"] is None:
                return {"action": "NONE", "events": len(st["events"])}
            fd = os.open(self.log, os.O_RDWR)
            try:
                os.ftruncate(fd, st["torn_tail"]["offset"]); os.fsync(fd)
            finally:
                os.close(fd)
            return {"action": "TRUNCATED_TORN_TAIL", "dropped_bytes": st["torn_tail"]["bytes"], "events": len(st["events"])}

    def status(self) -> dict:
        st = self.load()
        kinds: dict = {}
        for ev in st["events"]:
            kinds[ev["record_kind"]] = kinds.get(ev["record_kind"], 0) + 1
        return {"root": str(self.root), "events": len(st["events"]), "tip": st["tip"], "torn_tail": st["torn_tail"], "problems": st["problems"], "by_kind": kinds}

    # ------------------------------------------------------------ writes
    def put(self, kind: str, raw: dict, *, op_id: str, actor: str = "owner") -> tuple[dict, bool]:
        """Validate and append a record. Returns (event, duplicate). A retry with the same op_id and the same content is a
        no-op; the same op_id with different content is refused (E_OP_CONFLICT)."""
        if not isinstance(op_id, str) or not _OP.match(op_id):
            raise DeltaRefusal("OP_ID", "identifier of 8–128 characters [A-Za-z0-9._:-] required")
        rec, why = contracts.check(kind, raw)
        if rec is None:
            raise DeltaRefusal("INVALID_RECORD", f"{kind}: " + "; ".join(why))
        future = future_timestamps(rec)
        if future:
            raise DeltaRefusal("FUTURE_TIMESTAMP", "; ".join(future) + " — an observation/creation/decision time cannot be later than the time of recording (no placeholders)")
        with self._locked():
            st = self.load()
            if st["torn_tail"]:
                raise DeltaRefusal("E_TORN_TAIL", "an interrupted write left a torn tail; run recover() first")
            if st["problems"]:
                raise DeltaRefusal("E_CHAIN", json.dumps(st["problems"]))
            for ev in st["events"]:
                if ev["op_id"] == op_id:
                    if ev["record_kind"] == kind and ev["payload"]["record_id"] == rec["record_id"]:
                        return ev, True
                    raise DeltaRefusal("E_OP_CONFLICT", f"op_id {op_id!r} already used for different content")
            idf = contracts.ID_FIELD[kind]
            if kind in ("Fact", "Source", "Obligation", "ModelRevision", "ChangeProposal", "ReviewDecision", "TaskSetup", "CostEvent", "Registrant", "SuccessionEvent", "FactReview", "WatchIntake"):
                for ev in st["events"]:
                    if ev["record_kind"] == kind and ev["payload"].get(idf) == rec[idf]:
                        if kind == "Source" and ev["payload"]["version"] != rec["version"]:
                            continue      # a new version of a source is an amendment, recorded beside the old one
                        raise DeltaRefusal("DUPLICATE_ID", f"{kind} {rec[idf]!r} already recorded (append a new id or a new version)")
            if kind == "Fact" and rec.get("derived_from"):       # a derived value cannot be public before its inputs
                from v9.delta.chronology import check_new_derived
                why = check_new_derived(rec, [ev["payload"] for ev in st["events"] if ev["record_kind"] == "Fact"])
                if why:
                    raise DeltaRefusal("DERIVED_BEFORE_INPUTS", why)
            if kind in ("Fact", "Obligation") and rec.get("supersedes"):
                if not any(ev["record_kind"] == kind and ev["payload"][idf] == rec["supersedes"] for ev in st["events"]):
                    raise DeltaRefusal("UNKNOWN_SUPERSEDED_RECORD", rec["supersedes"])
            if kind == "Obligation":
                superseded_now = {rec.get("supersedes")}
                for ev in st["events"]:
                    if ev["record_kind"] == "Obligation" and ev["payload"]["dedup_key"] == rec["dedup_key"] and ev["payload"]["obligation_id"] not in superseded_now:
                        raise DeltaRefusal("DUPLICATE_OBLIGATION", f"same entity/counterparty/kind/ceiling/dates as {ev['payload']['obligation_id']} — the same contract may not be counted twice")
            if kind == "FactReview":
                fact = next((ev["payload"] for ev in st["events"] if ev["record_kind"] == "Fact" and ev["payload"]["fact_id"] == rec["fact_id"]), None)
                if fact is None:
                    raise DeltaRefusal("UNKNOWN_FACT", rec["fact_id"])
                if fact["record_id"] != rec["fact_record_id"]:
                    raise DeltaRefusal("STALE_FACT_REVIEW", "the review binds different fact bytes than the ledger holds")
            if kind == "Source" and rec.get("supersedes"):
                if not any(ev["record_kind"] == "Source" and ev["payload"]["source_id"] == rec["supersedes"] for ev in st["events"]):
                    raise DeltaRefusal("UNKNOWN_SUPERSEDED_SOURCE", rec["supersedes"])
            body = {"seq": len(st["events"]) + 1, "record_kind": kind, "record_id": rec["record_id"], "op_id": op_id,
                    "payload": rec, "recorded_at": now_ts(), "actor": actor, "prev_hash": st["tip"]}
            body["event_hash"] = digest(body)
            line = canonical_json(body) + b"\n"
            created = not self.log.exists()
            fd = os.open(self.log, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
            try:
                n = os.write(fd, line)
                if n != len(line):
                    raise DeltaRefusal("E_SHORT_WRITE", f"{n} of {len(line)} bytes")
                os.fsync(fd)
            finally:
                os.close(fd)
            if created:
                dfd = os.open(self.root, os.O_RDONLY)
                try:
                    os.fsync(dfd)
                finally:
                    os.close(dfd)
            return body, False

    # ------------------------------------------------------------ reads
    def events(self, kind: str | None = None) -> list[dict]:
        st = self.load()
        if st["problems"]:                                              # R0340-INT-01: a break used to end the replay silently, so every record after an
            raise chain_refusal(st["problems"][0])                      # altered, removed or reordered one vanished from every reader; now typed, nothing read
        return [ev for ev in st["events"] if kind is None or ev["record_kind"] == kind]

    def records(self, kind: str) -> list[dict]:
        return [ev["payload"] for ev in self.events(kind)]

    def get(self, kind: str, rid: str) -> dict | None:
        """Latest record of `kind` with that id (for Source: the highest version)."""
        idf = contracts.ID_FIELD[kind]; found = None
        for rec in self.records(kind):
            if rec.get(idf) == rid:
                found = rec
        return found

    def source_versions(self, source_id: str) -> list[dict]:
        return [s for s in self.records("Source") if s["source_id"] == source_id]

    def tip(self) -> str:
        return self.load()["tip"]


def chain_refusal(problem: dict) -> DeltaRefusal:
    """R0340-INT-01: the typed refusal for a committed line of delta.jsonl that does not continue the digest chain (or is not a record)."""
    if problem.get("problem") == "CHAIN_BREAK":
        return DeltaRefusal("E_CHAIN", f"{JOURNAL}: record {problem.get('seq')} does not continue the digest chain (a record was changed, removed or reordered); no record was read from it and nothing was written")
    return DeltaRefusal("E_CHAIN", f"{JOURNAL}: the line at byte {problem.get('offset')} is not a whole record; no record was read from it and nothing was written")


def current(records: list[dict], id_field: str) -> list[dict]:
    """Records not superseded by a later record of the same kind (superseded drafts stay in the journal)."""
    gone = {r["supersedes"] for r in records if r.get("supersedes")}
    return [r for r in records if r[id_field] not in gone]
