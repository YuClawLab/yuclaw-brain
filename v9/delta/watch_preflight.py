"""Read-only preflight of a delivered watch report (V10 R03-12 W11). Stages stay separate: delivery, schema, binding, source availability, import, recomputation.
Producer receipts are ordinary data. A receipt is compared to the report by digest; a path or instruction inside it is never opened or followed. A
delivered report is not a valid report, a valid report is not bound to anything, and an UNBOUND finding is not a financial result. Nothing is written."""
from __future__ import annotations

import hashlib
import json
import pathlib

from v9.delta import bindings as B, source_view as SV, watch_adapter as WA

SCHEMA = "yuclaw.watch-preflight/1"
MAX_RECEIPT_BYTES = 200_000
NEXT = {"en": {"RECEIPT_MISSING": "Ask the producer for the delivery receipt for this report.", "RECEIPT_DIGEST_MISMATCH": "This receipt is for another report: ask the producer for the matching one.", "REFUSED": "The report does not meet the import rules. Ask the producer for a corrected report; the importer will not be loosened.", "UNBOUND": "No saved question uses this source. Propose a binding if one should; a proposal is not a match.", "SOURCE_PENDING": "Add the source document through a permitted route.", "READY": "Your decision: run the import only if you want these findings on the desk.", "NO_FINDINGS": "Nothing in this report needs action."},
        "fr": {"RECEIPT_MISSING": "Demandez au producteur le reçu de livraison de ce rapport.", "RECEIPT_DIGEST_MISMATCH": "Ce reçu concerne un autre rapport : demandez au producteur le reçu correspondant.", "REFUSED": "Le rapport ne respecte pas les règles d'import. Demandez un rapport corrigé au producteur ; l'importateur ne sera pas assoupli.", "UNBOUND": "Aucune question enregistrée n'utilise cette source. Proposez une liaison si nécessaire ; une proposition n'est pas une correspondance.", "SOURCE_PENDING": "Ajoutez le document source par une voie autorisée.", "READY": "À vous de décider : lancez l'import seulement si vous voulez ces constats sur le bureau.", "NO_FINDINGS": "Rien dans ce rapport ne demande d'action."}}


def receipts(inbox) -> list:
    d = pathlib.Path(inbox) / "delivery_receipts"; out = []
    if not d.is_dir():
        return out
    for p in sorted(d.iterdir()):
        if p.is_symlink() or not p.is_file() or p.suffix != ".json" or p.stat().st_size > MAX_RECEIPT_BYTES:
            continue
        try:
            r = json.loads(p.read_text())
        except ValueError:
            out.append({"file": p.name, "state": "UNPARSEABLE"}); continue
        if isinstance(r, dict):
            out.append({"file": p.name, "state": "PARSED", "status": r.get("status"), "sha256": r.get("sha256"), "local_sha256": r.get("local_sha256"), "named_report_file": pathlib.PurePosixPath(str(r.get("remote_path") or "")).name or None, "schema": r.get("schema")})
    return out


def _delivery(report_sha: str, report_name: str, embedded, rs: list) -> dict:
    match = [r for r in rs if r.get("sha256") == report_sha or r.get("local_sha256") == report_sha]
    named = [r for r in rs if r.get("named_report_file") == report_name and r not in match]
    base = {"file_hash_matches_name": report_name == f"report-{report_sha}.json", "embedded_delivery_field": embedded, "receipts_considered": [r["file"] for r in rs]}
    if match:
        delivered = match[0].get("status") == "DELIVERED_AND_HASH_VERIFIED"
        return base | {"state": "DELIVERED_RECEIPT_MATCHES" if delivered else "RECEIPT_STATUS_NOT_DELIVERED", "receipt": match[0]["file"], "explanation": "A receipt from the producer names this exact digest. An older status inside the report itself is kept as written; reports are immutable." if embedded else "A receipt from the producer names this exact digest."}
    if named:
        return base | {"state": "RECEIPT_DIGEST_MISMATCH", "receipt": named[0]["file"], "explanation": "A receipt names this report file, but for a different digest."}
    return base | {"state": "RECEIPT_MISSING", "explanation": "No producer receipt for this digest is on this machine."}


def preflight(desk, report_name: str, lang: str = "en") -> dict:
    inbox = pathlib.Path(WA.config(desk.root)["inbox"]); p = inbox / report_name
    if pathlib.PurePosixPath(report_name).name != report_name or not report_name.startswith("report-") or not p.is_file():
        return {"schema": SCHEMA, "report": report_name, "state": "NOT_FOUND"}
    raw = p.read_bytes(); sha = hashlib.sha256(raw).hexdigest()
    try:
        rep = json.loads(raw)
    except ValueError:
        rep = {}
    ins = B.inspect_report(desk, p); rs = receipts(inbox); delivery = _delivery(sha, report_name, rep.get("delivery") if isinstance(rep, dict) else None, rs)
    strict = ins.get("strict_import"); reasons = ins.get("strict_import_reasons") or []; findings = ins.get("findings") or []
    binding = [{"id": f.get("id"), "state": "BOUND" if f.get("rule_id") else "UNBOUND", "rule_id": f.get("rule_id"), "invalid_reasons": f.get("invalid_reasons") or [], "instruction_like": bool(f.get("instruction_like")), "activates_provider": False} for f in findings]
    unbound = sum(1 for b in binding if b["state"] == "UNBOUND"); srcs = []
    for f in findings:
        for s_ in f.get("sources") or []:
            if s_.get("url"):
                srcs.append({"finding": f.get("id"), "url": s_["url"], "archived_versions": len(SV.snapshots(desk, s_["url"])) if str(s_["url"]).startswith(("http://", "https://", "fixture://")) else None})
    pending = [s_ for s_ in srcs if not s_["archived_versions"]]
    schema = {"state": "WOULD_IMPORT" if strict == "WOULD_IMPORT" else "REFUSED", "reasons": reasons}
    src_state = "NOT_REQUIRED" if not srcs else ("ALL_ARCHIVED" if not pending else "SOME_SOURCES_NOT_ARCHIVED")
    predicted = "WOULD_REFUSE" if schema["state"] == "REFUSED" else ("WOULD_RECORD_FINDINGS_UNBOUND" if unbound == len(binding) and binding else "WOULD_PROCESS")
    key = "RECEIPT_MISSING" if delivery["state"] == "RECEIPT_MISSING" else (delivery["state"] if delivery["state"] == "RECEIPT_DIGEST_MISMATCH" else ("REFUSED" if schema["state"] == "REFUSED" else ("NO_FINDINGS" if not binding else ("UNBOUND" if unbound else ("SOURCE_PENDING" if pending else "READY")))))
    return {"schema": SCHEMA, "report": report_name, "digest": sha, "stages": {"delivery": delivery, "schema": schema, "binding": {"state": "NO_FINDINGS" if not binding else ("ALL_UNBOUND" if unbound == len(binding) else ("SOME_BOUND" if unbound else "ALL_BOUND")), "findings": binding}, "source_availability": {"state": src_state, "sources": srcs[:40], "not_archived": len(pending)},
            "import": {"state": "NOT_RUN", "predicted_isolated_outcome": predicted, "note": "a prediction from the inspected report; nothing was imported"}, "recomputation": {"state": "NOT_RUN", "note": "no draft was recomputed; a finding bound to no rule cannot recompute anything and is not a no-change result"}}, "waiting_on": key, "next_action": NEXT["fr" if lang == "fr" else "en"][key], "authority": "NONE"}

# R03-43 xl: French typography (’ and U+00A0 before ; : ! ?) of this module's French display tables; keys, codes and stored records unchanged
from v9.delta import frtypo as _frtypo  # noqa: E402
_frtypo.fr_tables(NEXT)
