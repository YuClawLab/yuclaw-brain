"""Frozen evaluation tasks (B09). A task is a historical source pair for one issuer: an annual report and the next
interim report, replayed strictly as of the second document's filing date. Development and holdout are separated by
ISSUER (no issuer appears in both) and each split covers the same two periods. Issuers already used during development
may only be development cases. The task file is written once (never overwritten) and every task starts LABELS_PENDING;
no score is produced until genuine owner labels exist."""
from __future__ import annotations

import hashlib
import json
import pathlib

from v3.receipts.contracts import digest
from v9.delta.contracts import DeltaRefusal

SCHEMA = "yuclaw.delta.eval-tasks/1"


def order_key(ticker: str, salt: str) -> str:
    return hashlib.sha256(f"{salt}:{ticker}".encode()).hexdigest()


def split(eligible_holdout: list[str], touched: list[str], *, n_dev: int, n_holdout: int, salt: str) -> dict:
    """Deterministic, salt-recorded selection; touched issuers can never enter the holdout."""
    if set(eligible_holdout) & set(touched):
        raise DeltaRefusal("CONTAMINATED_HOLDOUT", ", ".join(sorted(set(eligible_holdout) & set(touched))))
    hold = sorted(eligible_holdout, key=lambda t: order_key(t, salt))[:n_holdout]
    dev = sorted(touched, key=lambda t: order_key(t, salt))[:n_dev]
    if len(hold) < n_holdout or len(dev) < n_dev:
        raise DeltaRefusal("NOT_ENOUGH_ISSUERS", f"dev {len(dev)}/{n_dev}, holdout {len(hold)}/{n_holdout}")
    return {"dev": dev, "holdout": hold, "salt": salt, "unused_eligible": sorted(set(eligible_holdout) - set(hold))}


def make_task(ticker: str, split_name: str, period: str, annual: dict, interim: dict, cik: str) -> dict:
    if interim["filing_date"] <= annual["filing_date"]:
        raise DeltaRefusal("PAIR_ORDER", f"{ticker}: interim must follow the annual report")
    t = {"ticker": ticker, "cik": cik, "split": split_name, "period": period,
         "documents": [{"role": "baseline_annual", **{k: annual[k] for k in ("accession", "form", "filing_date", "report_date", "primary_document")}},
                       {"role": "new_evidence_interim", **{k: interim[k] for k in ("accession", "form", "filing_date", "report_date", "primary_document")}}],
         "as_of": interim["filing_date"], "replay_rule": "only documents filed on or before as_of; later disclosures are excluded",
         "label_status": "LABELS_PENDING", "labels_required": 4, "labels": []}
    t["task_id"] = f"eval:{split_name}:{ticker}:{period}"
    return t


def freeze(path, tasks: list[dict], meta: dict) -> dict:
    p = pathlib.Path(path)
    if p.exists():
        raise DeltaRefusal("FROZEN_EXISTS", f"{p} is frozen; write a new version instead")
    ids = [t["task_id"] for t in tasks]
    if len(set(ids)) != len(ids):
        raise DeltaRefusal("DUPLICATE_TASK", "task ids must be unique")
    dev_iss = {t["ticker"] for t in tasks if t["split"] == "dev"}; hold_iss = {t["ticker"] for t in tasks if t["split"] == "holdout"}
    if dev_iss & hold_iss:
        raise DeltaRefusal("ISSUER_LEAK", ", ".join(sorted(dev_iss & hold_iss)))
    doc = {"schema": SCHEMA, **meta, "tasks": tasks, "counts": {"dev": sum(t["split"] == "dev" for t in tasks), "holdout": sum(t["split"] == "holdout" for t in tasks)},
           "evaluation_status": "LABELS_PENDING — no precision/coverage figure exists until owner labels are recorded"}
    doc["digest"] = digest({k: v for k, v in doc.items() if k != "frozen_at"})
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp"); tmp.write_text(json.dumps(doc, indent=2) + "\n"); tmp.replace(p)
    return doc


def score(doc: dict) -> dict:
    """Refuses to score while labels are missing; counts only OWNER labels."""
    owner = [l for t in doc["tasks"] for l in t.get("labels", []) if l.get("reviewer_role") == "OWNER"
             and isinstance(l.get("authentication"), dict) and l["authentication"].get("method") in ("LOCAL_CONFIRMED_WEB", "LOCAL_CONFIRMED_TERMINAL")]   # a declared role in a file is not a label
    if len(owner) < 160:
        return {"status": "LABELS_PENDING", "owner_labels": len(owner), "required": 160, "precision": None, "coverage": None}
    raise DeltaRefusal("NOT_IMPLEMENTED_UNTIL_LABELS", "scoring is implemented against real labels when they exist")
