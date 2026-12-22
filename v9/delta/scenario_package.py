"""R03-37 W01: one saved scenario as a self-contained package a recipient can recompute offline.

The package carries the case (sourced inputs with their evidence references), the saved record (assumptions, contract, typed dimensions) and the
expected result digest. A reader that does not implement every declared semantics refuses the whole package before it calculates anything."""
from __future__ import annotations

import hashlib
import io
import json
import zipfile

from v9.delta import isolation as _ISO                 # R03-48 wp: archives are opened only by the protected reader
from v9.delta import workspace as w
from v9.delta.contracts import AUTHENTICITY_UNSIGNED, DeltaRefusal

SCHEMA = "yuclaw.scenario.package/1"
PARTS = ("case.json", "record.json", "expected.json")
IMPLEMENTED = (w.SCENARIO_SCHEMA, w.SCENARIO_SCHEMA_EXACT, w.SCENARIO_SCHEMA_TYPED, w.PRECISION_FULL, w.SCALE_CONVERSION)
MAX_BYTES = 5_000_000
FIGURES = ("cash_after_obligations", "closing_usable_cash", "shares_period_end", "per_share", "hurdle_operating_cash", "hurdle_gap")
_j = lambda o: json.dumps(o, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()      # noqa: E731
_sha = lambda b: hashlib.sha256(b).hexdigest()      # noqa: E731


def figures(res: dict) -> dict:
    return {y: {k: v for k, v in res["waterfall"][y].items() if k in FIGURES} for y in res["window"]}


def _manifest(case, rec, sem, components) -> dict:
    """Everything the manifest says is derived from the case and the record, so a recipient can compare it exactly."""
    return {"schema": SCHEMA, "required_semantics": sem, "entity": case["entity"], "scenario": {"id": rec["scenario_id"], "version": rec["version"], "name": rec["name"]}, "unit": case.get("unit"), "components": components,
            "status": "DRAFT — nothing in this package is an approval", "replay": "python3 -m v9.delta scenario-verify <this zip>"}


def _record_ok(case, rec) -> bool:
    exact = w.scenario_exact(rec)
    return (isinstance(case, dict) and isinstance(rec["assumptions"], dict) and isinstance(rec["version"], int) and not isinstance(rec["version"], bool) and rec["version"] >= 1 and all(isinstance(rec[k], str) and len(rec[k]) <= 200 for k in ("name", "scenario_id", "saved_at", "schema"))
            and w._SID.match(rec["scenario_id"]) is not None and rec["entity"] == case["entity"] and isinstance(case["entity"], str) and (not exact or (rec.get("precision") == w.PRECISION_FULL and rec.get("units") == w.scenario_units(case) and rec.get("dimensions", w.case_dimensions(case)) == w.case_dimensions(case))))


def build(case: dict, store, scenario_id: str, version: int | None = None) -> bytes:
    ro = store.reopen(case, scenario_id, version); rec = ro["record"]
    if ro["status"] != "REPRODUCED":
        raise DeltaRefusal("SCENARIO_UNITS" if ro.get("limitation") else "SCENARIO_PACKAGE", ro.get("limitation") or "the case or the calculation changed since this version was saved; save a new version, then make its package")
    sem = [rec["schema"]] + ([w.PRECISION_FULL] if w.scenario_exact(rec) else []) + ([w.SCALE_CONVERSION] if ro["result"].get("dimensions") else [])
    parts = {"case.json": _j(case), "record.json": _j(rec), "expected.json": _j({"result_digest": rec["result_digest"], "figures": figures(ro["result"])})}
    man = _manifest(case, rec, sem, {k: _sha(v) for k, v in parts.items()})
    bio = io.BytesIO()
    with zipfile.ZipFile(bio, "w", zipfile.ZIP_DEFLATED) as z:
        for n, b in [("MANIFEST.json", _j(man))] + sorted(parts.items()):
            z.writestr(zipfile.ZipInfo(n, date_time=(2026, 1, 1, 0, 0, 0)), b)
    return bio.getvalue()


def manifest(data: bytes) -> dict | None:
    """The manifest when the bytes are a scenario package; None for any other file."""
    try:
        with _ISO.open_zip(data) as z:
            m = json.loads(z.read("MANIFEST.json")) if z.getinfo("MANIFEST.json").file_size < 200_000 else None
    except Exception:                                                                 # noqa: BLE001 — not a readable zip with a manifest
        return None
    return m if isinstance(m, dict) and m.get("schema") == SCHEMA else None


def verify(data: bytes) -> dict:
    """Offline recomputation. REFUSED (nothing calculated) for an unknown semantics or altered bytes; nothing is imported."""
    out = {"schema": "yuclaw.scenario-package-verification/1", "network": "NOT_USED", "authority_imported": "NONE", "authenticity": AUTHENTICITY_UNSIGNED}
    refuse = lambda code, why: out | {"result": "REFUSED", "code": code, "reason": why}      # noqa: E731
    m = manifest(data)
    if m is None:
        return refuse("PACKAGE_SCHEMA_UNSUPPORTED", "not a scenario package this reader knows")
    sem = m.get("required_semantics"); unknown = [s for s in sem if s not in IMPLEMENTED] if isinstance(sem, list) and sem else ["(none declared)"]
    if unknown:
        return refuse("SEMANTICS_UNSUPPORTED", f"this reader does not implement {', '.join(map(str, unknown))}; nothing was calculated")
    try:
        with _ISO.open_zip(data) as z:
            if sorted(z.namelist()) != sorted(("MANIFEST.json",) + PARTS) or sum(i.file_size for i in z.infolist()) > MAX_BYTES:
                return refuse("PACKAGE_CONTENT", "unexpected files or size")
            raw = {n: z.read(n) for n in PARTS}
        if {n: _sha(b) for n, b in raw.items()} != m.get("components"):
            return refuse("PACKAGE_ALTERED", "a component does not match its recorded hash")
        case, rec, exp = (json.loads(raw[n]) for n in PARTS)
        if rec["digest"] != w.digest({k: v for k, v in rec.items() if k != "digest"}) or rec["case_digest"] != w.digest(case) or rec["schema"] not in sem:
            return refuse("PACKAGE_ALTERED", "the saved scenario does not match its own digest, its case or the declared contract")
        need = [rec["schema"]] + ([w.PRECISION_FULL] if w.scenario_exact(rec) else []) + ([w.SCALE_CONVERSION] if rec["schema"] == w.SCENARIO_SCHEMA_TYPED else [])
        if sem != need or not _record_ok(case, rec) or m != _manifest(case, rec, sem, m["components"]) or not isinstance(exp, dict):
            return refuse("PACKAGE_ALTERED", "what the package says about itself does not match its case and saved scenario")
        why = w.record_limit(case, rec)
        if why:
            return refuse("SCENARIO_UNITS", why)
        res = w.contract_run(case, rec["assumptions"], w.scenario_exact(rec))
    except DeltaRefusal as exc:
        return refuse(exc.code, str(exc).split(": ", 1)[-1])
    except Exception as exc:                                                          # noqa: BLE001 — a hostile or damaged package is refused, whatever it breaks
        return refuse("PACKAGE_CONTENT", f"unreadable component ({type(exc).__name__})")
    fig = figures(res); ok = res["result_digest"] == rec["result_digest"] == exp.get("result_digest") and fig == exp.get("figures")
    return out | {"result": "REPRODUCED" if ok else "NOT_REPRODUCED", "entity": case["entity"], "scenario": {k: rec[k] for k in ("scenario_id", "version", "name", "saved_at", "schema")}, "unit": case.get("unit"), "dimensions": w.case_dimensions(case), "figures": fig,
                  "assumptions": rec["assumptions"], "migration": rec.get("migration"), "case": {"version": case.get("version"), "as_of": case.get("as_of"), "digest": rec["case_digest"]}, "status": "DRAFT"}
