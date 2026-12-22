"""Narrow customer-workbook adapter. Reads only named ranges that resolve to single cells; refuses macro-enabled files and
workbooks with external links; never executes anything. Formula calculation support: NONE — a formula cell's cached value
is reported as CACHED_FORMULA_VALUE (not recalculated) and refused as a model input unless the caller explicitly accepts
cached values. Apply-to-copy writes a NEW file only for an APPROVED, current proposal and only when the original's bytes
still match the baseline digest taken at mapping time; the original workbook is never opened for writing."""
from __future__ import annotations

import hashlib
import pathlib
import shutil

from v9.delta import isolation as ISO
from v9.delta import proposal as prop
from v9.delta.contracts import DeltaRefusal
from v9.delta.store import DeltaStore

ALLOWED_SUFFIXES = (".xlsx",)


def _sha(path) -> str:
    return hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()


def _resolve(wb, name: str):
    dn = wb.defined_names.get(name)
    if dn is None:
        raise DeltaRefusal("NAMED_RANGE_MISSING", name)
    dests = list(dn.destinations)
    if len(dests) != 1:
        raise DeltaRefusal("NAMED_RANGE_NOT_SIMPLE", f"{name}: {len(dests)} destinations")
    sheet, ref = dests[0]
    ref = ref.replace("$", "")
    if ":" in ref:
        raise DeltaRefusal("NAMED_RANGE_NOT_SIMPLE", f"{name}: {ref} is a range, a single cell is required")
    return sheet, ref


def read_mapping(path, mapping: dict, *, accept_cached_formula_values: bool = False) -> dict:
    p = pathlib.Path(path)
    if p.suffix.lower() not in ALLOWED_SUFFIXES:
        raise DeltaRefusal("WORKBOOK_TYPE", f"{p.suffix} refused (macro-enabled or legacy formats are not read)")
    data = p.read_bytes()                                               # R03-48 wp: both readings are made by the protected reader
    wb_f = ISO.load_workbook(data, data_only=False, keep_links=True)
    if getattr(wb_f, "_external_links", None):
        raise DeltaRefusal("EXTERNAL_LINKS", f"{len(wb_f._external_links)} external link(s); links are not followed or refreshed")
    wb_v = ISO.load_workbook(data, data_only=True)
    out = {}
    for slot, name in mapping.items():
        sheet, ref = _resolve(wb_f, name)
        cf = wb_f[sheet][ref]; cv = wb_v[sheet][ref]
        if cf.data_type == "f":
            st = "CACHED_FORMULA_VALUE"
            if not accept_cached_formula_values:
                out[slot] = {"named_range": name, "cell": f"{sheet}!{ref}", "value": None, "status": st, "formula": str(cf.value), "cached": None if cv.value is None else str(cv.value),
                             "note": "formula not recalculated by YUCLAW; cached value not used as a model input"}
                continue
            val = cv.value
        else:
            st, val = "LITERAL", cf.value
        out[slot] = {"named_range": name, "cell": f"{sheet}!{ref}", "value": None if val is None else str(val), "status": st if val is not None else "EMPTY"}
    return {"path": str(p), "sha256": _sha(p), "mapping": mapping, "values": out, "formula_calculation_support": "NONE"}


def apply_to_copy(store: DeltaStore, *, proposal_id: str, original_path, out_path, mapping: dict, expected_sha256: str) -> dict:
    """Copy the original to out_path and write the proposal's after-values into the mapped single cells of the COPY."""
    st = prop.state(store, proposal_id)
    if st["state"] != "APPROVED":
        raise DeltaRefusal("NOT_APPROVED", f"proposal state is {st['state']}: " + "; ".join(st["staleness"] or []))
    elig = prop.application_eligibility(store, proposal_id)
    if not elig["eligible"]:
        raise DeltaRefusal("NOT_ELIGIBLE", "; ".join(elig["reasons"]))       # even an approved proposal is not applied on defective evidence
    orig, out = pathlib.Path(original_path).resolve(), pathlib.Path(out_path).resolve()
    if orig == out:
        raise DeltaRefusal("WOULD_OVERWRITE_ORIGINAL", str(orig))
    if out.exists():
        raise DeltaRefusal("OUTPUT_EXISTS", str(out))
    before = _sha(orig)
    if before != expected_sha256:
        raise DeltaRefusal("STALE_WORKBOOK", "the original workbook changed since its mapping was read")
    p = store.get("ChangeProposal", proposal_id); vals = {c["after"]["slot"]: c["after"]["value"] for c in p["changes"]}
    unmapped = sorted(s for s in vals if s not in mapping)
    if unmapped:
        raise DeltaRefusal("UNMAPPED_SLOT", ", ".join(unmapped))
    shutil.copyfile(orig, out)
    data = out.read_bytes(); wb = ISO.load_workbook(data)                # R03-48 wp: read and rewritten by the protected reader
    written = []; changes = []
    for slot, v in vals.items():
        sheet, ref = _resolve(wb, mapping[slot]); c = wb[sheet][ref]
        if c.data_type == "f":
            raise DeltaRefusal("TARGET_IS_FORMULA", f"{mapping[slot]} holds a formula; apply-to-copy writes literals only")
        changes.append((sheet, ref, None if v is None else __import__("decimal").Decimal(v))); written.append({"slot": slot, "cell": f"{sheet}!{ref}", "value": v})
    out.write_bytes(ISO.xlsx_write(data, changes))
    after_orig = _sha(orig)
    if after_orig != before:
        raise DeltaRefusal("ORIGINAL_CHANGED", "the original workbook bytes changed during apply")      # never expected; checked anyway
    return {"original": str(orig), "original_sha256_unchanged": after_orig, "copy": str(out), "copy_sha256": _sha(out), "written": written, "proposal_id": proposal_id,
            "note": "values only; no formulas recalculated; the original was opened read-only"}
