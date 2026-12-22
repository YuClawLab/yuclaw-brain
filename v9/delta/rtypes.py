"""One record-type registry for forks and reference packages (V10 R03-15 S0). Every stored record type has exactly one
declared rule:

COPY       a mutable draft: the fork (or recipient) gets a new record with a new id and an explicit old-to-new map.
REFERENCE  an immutable or owner-held record: referenced by id/revision or content hash, never copied, never re-owned.
REFUSE     a type whose authority or bytes must not travel: its presence in a required closure refuses the fork/package.

The set of types that EXIST is discovered independently of this registry (`discover`): from the serialized stores
themselves (each line's `kind` and body `schema`) and from the code's declared kinds (research.KINDS, rproject.MEMBER_KINDS).
A discovered type with no rule here is UNDECLARED and refused; the registry alone never decides what exists."""
from __future__ import annotations

import json
import pathlib

from v9.delta import jsonl_tail as JT

REGISTRY_VERSION = "yuclaw.record-type-registry/2"            # R03-16: new research kinds (registry/1 types unchanged)

# research-store kinds (desk/review/research.jsonl)
RESEARCH = {
    "PROJECT": "COPY", "SCHEDULE": "COPY", "FINANCING": "COPY", "FIN_COMPARISON": "COPY", "WITNESS": "COPY",
    "CONTEXT_BINDING": "COPY", "SUPPORT_PACKET": "COPY", "NOTE": "COPY", "FUNDING_PLAN": "COPY", "CITATION_CONTEXT": "COPY",
    "BRIDGE": "COPY", "RECONCILIATION": "COPY", "FRONTIER": "COPY", "WORKPLAN": "COPY", "CONFLICT_NOTE": "COPY",
    "BOARD": "COPY", "BATCH": "COPY", "TEMPLATE": "COPY",
    "CHECKPOINT": "REFERENCE",        # the forked checkpoint is provenance; checkpoints are never rewritten
    "CORRECTION": "REFERENCE",        # pending owner draft corrections: referenced, never duplicated or re-owned
    "BINDING": "REFERENCE",           # pending source-binding proposals (owner disposition)
    "SOURCE_REQUEST": "REFERENCE", "PRIORITY": "REFERENCE", "WB_MAPPING": "REFERENCE",
    "WB_RETURN": "REFERENCE",         # a returned workbook file record: workbook bytes are never copied by a fork
    "REVIEW_SESSION": "REFUSE",       # owner review sessions never become inherited authority
    "FORK_TXN": "REFERENCE",          # fork transaction markers stay with the store that wrote them
    "SOURCE_REVISION": "COPY",        # R03-16: a proposed source revision (draft; its children are ordinary drafts)
    "REVISION_TXN": "REFERENCE",      # R03-16: revision transaction markers stay with the store that wrote them
    "SENSITIVITY": "COPY",            # R03-16: a bounded sensitivity run (declared axes, order, cursor, tested rows)
    "ETF_HOLDINGS": "COPY",           # R03-16: a dated, typed holdings snapshot (draft research copy of a statement; source bytes are referenced by hash)
    "FUNDING_EXPORT": "REFERENCE",    # R03-16: the trusted local export record (the trust anchor stays with the store that wrote it; never copied)
    "COMPANY_LINK": "COPY",           # R03-16: a company condition shown beside dated ETF relationships (draft view)
}
# project member kinds that are not research records
MEMBER = {
    "QUESTION": "REFERENCE",          # a desk question at its pinned version (thesis store)
    "SCENARIO": "REFERENCE", "ETF": "REFERENCE", "COMPANY": "REFERENCE", "BRIEF": "REFERENCE",
    "RECON": "COPY",                  # member alias of the RECONCILIATION research kind (found UNDECLARED by the first discovery run, S0)
}
# immutable byte stores referenced by content hash
BYTES = {"SOURCE_DOCUMENT": "REFERENCE"}
RULES = ("COPY", "REFERENCE", "REFUSE")


def rule(kind: str) -> str:
    """The declared rule, or UNDECLARED (treated as REFUSE by every caller)."""
    return RESEARCH.get(kind) or MEMBER.get(kind) or BYTES.get(kind) or "UNDECLARED"


def table() -> dict:
    return {"version": REGISTRY_VERSION, "research": dict(RESEARCH), "member": dict(MEMBER), "bytes": dict(BYTES)}


def discover(store_paths=(), *, include_code: bool = True) -> dict:
    """Types that exist, found WITHOUT consulting this registry: every `kind` (and body `schema`) in the given JSONL stores,
    plus the code's declared research kinds and project member kinds."""
    kinds, schemas, partial = {}, {}, 0
    for p in store_paths:
        p = pathlib.Path(p)
        if not p.is_file():
            continue
        for line in JT.split(p.read_text(errors="replace")):                   # R0338-IR-02: records are "\n" lines
            if not line.strip():
                continue
            try:
                r = json.loads(line)
            except ValueError:
                partial += 1; continue
            k = r.get("kind"); kinds[k] = kinds.get(k, 0) + 1
            sc = (r.get("body") or {}).get("schema") if isinstance(r.get("body"), dict) else None
            schemas.setdefault(k, set()).add(sc)
    out = {"from_stores": kinds, "body_schemas": {k: sorted(map(str, v)) for k, v in schemas.items()}, "partial_lines": partial}
    if include_code:
        from v9.delta import research as R, rproject as P
        out["from_code"] = {"research_kinds": list(R.KINDS), "member_kinds": list(P.MEMBER_KINDS)}
    return out


def check(discovered: dict) -> dict:
    """Every discovered type against the registry. UNDECLARED types are listed and refused."""
    found = set(discovered.get("from_stores") or {}) | set((discovered.get("from_code") or {}).get("research_kinds") or []) | set((discovered.get("from_code") or {}).get("member_kinds") or [])
    rows = {k: rule(k) for k in sorted(found, key=str)}
    undeclared = sorted(k for k, v in rows.items() if v == "UNDECLARED")
    return {"registry": REGISTRY_VERSION, "types": rows, "undeclared": undeclared, "state": "REFUSED_UNDECLARED_TYPES" if undeclared else "ALL_DECLARED"}
