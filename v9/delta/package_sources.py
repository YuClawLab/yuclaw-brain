"""Local source attachments for a case package (V10 R03-12 W10). Packages stay reference-only: full documents do not travel. A recipient supplies
their own copies; this checks them by content and reports separately from arithmetic replay. Nothing is fetched, executed or imported.

Identity is the content hash; a filename is only used to say that a file was offered in place of a required one, which gives SOURCE_MISMATCH rather than
SOURCE_MISSING. The manifest and these records are integrity metadata, not a signature or a proof of who made them."""
from __future__ import annotations

import hashlib
import io
import json
import pathlib
import stat
import zipfile

from v9.delta import isolation as _ISO                 # R03-48 wp: archives are opened only by the protected reader
from v9.delta import observation as OB, passages as P, source_view as SV
from v9.delta.contracts import DeltaRefusal

SCHEMA = "yuclaw.case.package.evidence/1"
REPORT_SCHEMA = "yuclaw.package-source-check/1"
MAX_FILES = 5000
MAX_FILE_BYTES = 64_000_000
MAX_TOTAL_BYTES = 2_000_000_000
MAX_DEPTH = 8
MAX_RATIO = 400
ARCHIVE_PATH_REFUSED = "ARCHIVE_PATH_REFUSED"


def _qopen(d) -> list:
    from v9.delta.evidence import quantity_gaps
    q = d.get("quantity_reconciliation") or {}
    return quantity_gaps(q) if q.get("state") else []


def requirements_from_desk(desk, tid, version, completeness_doc) -> dict:
    """evidence.json for a package: what each required input cites, pinned where the records allow, with no document bytes."""
    reqs = []
    for r_ in completeness_doc["inputs"]:
        for i, d in enumerate(r_["citations"]):
            c = d["citation"]; b = SV.fact_binding(desk, c["fact_id"]) if c.get("fact_id") else None
            ob = None
            if c.get("value") is not None and c.get("unit"):
                from v9.delta.evidence import UNIT_SCALE
                if c["unit"] in UNIT_SCALE:
                    ob = OB.make(str(c["value"]), value=str(c["value"]), scale=UNIT_SCALE[c["unit"]], currency=c["unit"].split("_")[0] if c["unit"].startswith(("CAD", "USD", "EUR", "GBP")) else None, unit="money" if c["unit"].startswith(("CAD", "USD", "EUR", "GBP")) else "other", metric=c.get("fact_id"), source={"doc_sha256": d["citation"].get("sha256")})
            quote = (b or {}).get("quote") or c.get("quote")
            reqs.append({"id": f'{r_["id"]}#{i}', "input": r_["id"], "name": (c.get("url") or "").rsplit("/", 1)[-1] or None, "url": c.get("url") or (b or {}).get("url"), "sha256": c.get("sha256"), "fact_id": c.get("fact_id"), "quote": quote, "quote_sha256": hashlib.sha256(quote.encode("utf-8")).hexdigest() if quote else None,
                         "text_view_sha256": (b or {}).get("text_view_sha256"), "byte_start": (b or {}).get("byte_start"), "byte_end": (b or {}).get("byte_end"), "occurrence": None, "observation": ob, "pin_state": d["document_identity"], "rights": "REFERENCE_ONLY", "included": False,
                         "quantity_open": _qopen(d), "quantity_note": "open points of the number's reading at export (date, currency, zero, sign); locating the passage again does not settle them"})
    return {"requirements": reqs, "omission_rule": "documents are referenced by content hash, URL and quotation; none is included. Supply your own copy to check it.", "rights": "REFERENCE_ONLY unless a controlled fictional fixture states otherwise", "note": "integrity metadata only; not a signature, not an identity proof, not an approval"}


def scan_dir(d) -> dict:
    """{sha256: {name, raw}} of the regular files under `d`, bounded. Symlinks are skipped and reported; nothing outside `d` is read."""
    root = pathlib.Path(d).resolve(); out, skipped = {}, []; total = 0; n = 0
    if not root.is_dir():
        return {"files": {}, "skipped": [{"path": str(d), "reason": "NOT_A_DIRECTORY"}]}
    for p in sorted(root.rglob("*")):
        rel = p.relative_to(root)
        if p.is_symlink():
            skipped.append({"path": str(rel), "reason": "SYMLINK_NOT_FOLLOWED"}); continue
        if not p.is_file():
            continue
        if not p.resolve().is_relative_to(root):                       # R03-15: a file reached through a linked folder is outside the root
            skipped.append({"path": str(rel), "reason": "OUTSIDE_ROOT_NOT_READ"}); continue
        if len(rel.parts) > MAX_DEPTH:
            skipped.append({"path": str(rel), "reason": "DEPTH_LIMIT"}); continue
        n += 1
        if n > MAX_FILES:
            skipped.append({"path": str(rel), "reason": "FILE_COUNT_LIMIT"}); break
        sz = p.stat().st_size
        if sz > MAX_FILE_BYTES or total + sz > MAX_TOTAL_BYTES:
            skipped.append({"path": str(rel), "reason": "SIZE_LIMIT"}); continue
        b = p.read_bytes(); total += len(b)
        out[hashlib.sha256(b).hexdigest()] = {"name": p.name, "raw": b}
    return {"files": out, "skipped": skipped}


def load_attachment_zip(data: bytes) -> dict:
    """Attachments from a zip, validated before any member is trusted. Refuses traversal, absolute or symlink members, conflicting duplicates and excessive expansion."""
    try:
        z = _ISO.open_zip(data)
    except zipfile.BadZipFile as exc:
        raise DeltaRefusal("ARCHIVE_UNREADABLE", str(exc)) from None
    seen: dict = {}; out = {}; total = 0
    infos = z.infolist()
    if len(infos) > MAX_FILES:
        raise DeltaRefusal("ARCHIVE_TOO_MANY_MEMBERS", f"{len(infos)} members")
    for i in infos:
        n = i.filename; parts = pathlib.PurePosixPath(n).parts
        if n.startswith(("/", "\\")) or ".." in parts or ":" in n or "\\" in n or not n.strip():
            raise DeltaRefusal(ARCHIVE_PATH_REFUSED, f"member path refused: {n!r}")
        if stat.S_ISLNK(i.external_attr >> 16):
            raise DeltaRefusal(ARCHIVE_PATH_REFUSED, f"symlink member refused: {n!r}")
        if i.is_dir():
            continue
        if i.file_size > MAX_FILE_BYTES or (i.compress_size and i.file_size / max(i.compress_size, 1) > MAX_RATIO):
            raise DeltaRefusal("ARCHIVE_EXPANSION_REFUSED", f"member {n!r} expands beyond the limit")
        total += i.file_size
        if total > MAX_TOTAL_BYTES:
            raise DeltaRefusal("ARCHIVE_EXPANSION_REFUSED", "total expansion beyond the limit")
        b = z.read(i); h = hashlib.sha256(b).hexdigest()
        if n in seen and seen[n] != h:
            raise DeltaRefusal("ARCHIVE_DUPLICATE_CONFLICT", f"member {n!r} appears twice with different contents")
        seen[n] = h; out[h] = {"name": pathlib.PurePosixPath(n).name, "raw": b}
    return {"files": out, "skipped": []}


def _check_one(q: dict, files: dict) -> dict:
    out = {"id": q["id"], "input": q.get("input"), "url": q.get("url"), "sha256": q.get("sha256"), "fact_id": q.get("fact_id")} | ({"quantity_open": q["quantity_open"]} if q.get("quantity_open") else {})
    if not q.get("sha256"):
        return out | {"state": "UNPINNED_REQUIREMENT", "why": "the citing record binds no document hash, so an attachment cannot be matched"}
    f = files.get(q["sha256"])
    if f is None:
        offered = q.get("name") and next((x for x in files.values() if x["name"] == q["name"]), None)
        return out | {"state": "SOURCE_MISMATCH" if offered else "SOURCE_MISSING"}
    v = SV.text_view_for(f["raw"]); out["bytes_match"] = True
    if q.get("observation") is not None and OB.verify(q["observation"])["state"] != "OK":
        return out | {"state": "OBSERVATION_DIGEST_MISMATCH"}
    if not q.get("quote"):
        return out | {"state": "ATTACHED_NO_QUOTATION_TO_LOCATE"}
    if q.get("text_view_sha256") and v.get("sha256") != q["text_view_sha256"]:
        return out | {"state": "DERIVATIVE_CHANGED", "text_view_sha256": v.get("sha256")}
    if q.get("byte_start") is not None:
        got = v["bytes"][q["byte_start"]:q["byte_end"]]
        if got != q["quote"].encode("utf-8"):
            return out | {"state": "LOCATOR_MISMATCH", "byte_start": q["byte_start"], "byte_end": q["byte_end"]}
        return out | {"state": "ATTACHED_AND_LOCATED", "location": {"byte_start": q["byte_start"], "byte_end": q["byte_end"]}}
    n = v["text"].count(q["quote"])
    if n == 0:
        return out | {"state": "LOCATION_UNAVAILABLE"}
    if n > 1 and not q.get("occurrence"):
        return out | {"state": "AMBIGUOUS_OCCURRENCES", "occurrences": n}
    if q.get("occurrence") and q["occurrence"] > n:
        return out | {"state": "LOCATOR_MISMATCH", "occurrence": q["occurrence"], "occurrences": n}
    return out | {"state": "ATTACHED_AND_LOCATED"}


_MISMATCH = ("SOURCE_MISMATCH", "LOCATOR_MISMATCH", "OBSERVATION_DIGEST_MISMATCH", "DERIVATIVE_CHANGED")
_OK = ("ATTACHED_AND_LOCATED", "ATTACHED_NO_QUOTATION_TO_LOCATE")


def check_requirements(reqs: list, files: dict) -> dict:
    rows = sorted((_check_one(q, files) for q in reqs), key=lambda r: r["id"]); n = len(rows); ok = sum(1 for r in rows if r["state"] in _OK); bad = [r for r in rows if r["state"] in _MISMATCH]; attached = sum(1 for r in rows if r.get("bytes_match"))
    coverage = "NO_REQUIREMENTS" if n == 0 else ("NONE_ATTACHED" if attached == 0 and not bad else ("COMPLETE" if ok == n else "INCOMPLETE"))
    return {"requirements": n, "located": ok, "attached_bytes": attached, "mismatches": [r["id"] for r in bad], "coverage": coverage, "state": "MISMATCH" if bad else coverage, "rows": rows}


def check(data: bytes, evidence_dir=None, attachments_zip: bytes | None = None) -> dict:
    """Source availability of one package, separate from its arithmetic. Writes nothing, fetches nothing, imports nothing."""
    from v9.delta import package as PK
    man, parts = PK.open_package(data)
    ver = PK.verify(data)
    ev = parts.get("evidence.json")
    out = {"schema": REPORT_SCHEMA, "thesis_id": man["thesis_id"], "thesis_version": man["thesis_version"], "package_schema": man["schema"], "arithmetic_replay": ver["result"], "network": "NOT_USED", "authority": "NONE", "owner_acceptance": "NOT_GRANTED", "note": "arithmetic and source availability are independent: a reproduced calculation does not mean its sources were present, and an attached source does not mean the calculation is right"}
    if ev is None:
        if (man["components"].get("evidence.json") or {}).get("omitted"):          # R03-43 xe (CH13): a /5 package whose sender left them out is not a format without them
            return out | {"source_availability": {"state": "EVIDENCE_REQUIREMENTS_OMITTED_BY_SENDER", "why": f'this {man["schema"]} package declares its evidence requirements omitted; source availability cannot be checked from it'}}
        return out | {"source_availability": {"state": "NO_EVIDENCE_REQUIREMENTS_IN_THIS_PACKAGE", "why": f'package format {man["schema"]} carries no evidence requirements'}}
    if attachments_zip is not None:
        files = load_attachment_zip(attachments_zip)
    elif evidence_dir is not None:
        files = scan_dir(evidence_dir)
    else:
        files = {"files": {}, "skipped": []}
    r = check_requirements(ev["requirements"], files["files"])
    return out | {"source_availability": r, "skipped_files": files["skipped"], "supplied_files": len(files["files"]), "omission_rule": ev.get("omission_rule")}
